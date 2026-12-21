"""
STEP 1 — Topic Selection (Visionary Minds Edition)

Uses Groq to generate a specific, surprising world-fact topic from a curated seed bank.
Categories are rotated evenly across all 15 types using a frequency-inverse score so no
single category dominates. Deduplication: token_set_ratio > 0.80 against today's produced videos.

Algorithm 1 — Trending Topic Arbitrage (Google Trends via pytrends):
  Fetches rising related queries per category. Trending seeds are ranked ahead
  of static seeds so the most timely topics are attempted first.
  Opportunity score = trend_value (0-100 from Google) for ranking.
  Results cached for _TREND_CACHE_TTL_HOURS hours to avoid rate-limiting.

Algorithm 4 — Saturation Filter (YouTube Data API v3):
  After a title is generated, checks the YouTube search result count.
  Skips topics with > _SATURATION_MAX_RESULTS existing videos.
  Falls back gracefully (passes filter) when YOUTUBE_API_KEY is not set.

Fallback: random seed title if Groq is unavailable.
"""
from groq_quota import post as quota_post

import json
import logging
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path

import requests

try:
    from rapidfuzz import fuzz as _fuzz
    def _sim(a: str, b: str) -> float:
        return _fuzz.token_set_ratio(a, b) / 100.0
except ImportError:
    def _sim(a: str, b: str) -> float:
        wa, wb = set(a.lower().split()), set(b.lower().split())
        if not wa or not wb:
            return 0.0
        return len(wa & wb) / len(wa | wb)

log = logging.getLogger(__name__)

CATEGORIES = ["SPACE", "SCIENCE", "HISTORY", "ANIMALS", "NATURE", "GEOGRAPHY", "OCEAN", "CULTURE",
              "TECHNOLOGY", "PSYCHOLOGY", "MYTHOLOGY", "MEDICINE", "MATHEMATICS", "ECONOMICS", "PHYSICS"]

# ── Algorithm 4 config ────────────────────────────────────────────────────────
# Saturation is measured by view velocity of top 10 results, NOT total result count.
# totalResults is a corpus-size signal, not competition density.
# Median views of top 10:
#   < 100,000        → PASS (low competition)
#   100k – 500k      → PASS with -10 score penalty
#   > 500,000        → REJECT (market already dominated)
_SATURATION_MEDIAN_PASS    = 100_000
_SATURATION_MEDIAN_PENALTY = 500_000

# ── Algorithm 1 config ────────────────────────────────────────────────────────
# Trend data is cached to avoid hammering Google Trends on every pipeline run.
_TREND_CACHE_TTL_HOURS = 6

# Search terms used to query YouTube autocomplete per category.
# These are question-format queries that match how real viewers actually search —
# not optimised marketing phrases. Autocomplete returns what people COMPLETE after
# typing these, giving us the highest-demand titles in each category.
_CATEGORY_SEARCH_TERMS: dict[str, list[str]] = {
    "SPACE": [
        "what would happen if the sun disappeared",
        "how big is the universe really",
        "why do black holes exist",
        "what is at the center of a black hole",
        "how far away is the nearest star",
        "why cant anything escape a black hole",
        "what is dark matter made of",
        "space facts that will blow your mind",
    ],
    "SCIENCE": [
        "why do we dream explained",
        "how does evolution actually work",
        "what is consciousness made of",
        "what happens inside an atom",
        "why do humans age science explained",
        "craziest scientific discoveries explained",
        "what is inside a proton",
        "how small can something get",
    ],
    "HISTORY": [
        "why did the roman empire fall",
        "what really happened to ancient egypt",
        "who actually built the pyramids",
        "what was life really like in ancient rome",
        "ancient mysteries science cannot explain",
        "what happened to the lost city of atlantis",
        "why did ancient civilizations disappear",
        "history facts nobody taught you",
    ],
    "ANIMALS": [
        "why are sharks afraid of dolphins",
        "how do octopuses see the world",
        "what animal is actually immortal",
        "why do cats purr science explained",
        "how do animals survive extreme cold",
        "most dangerous animals in the world facts",
        "why do dogs wag their tails science",
        "what animals can feel emotions",
    ],
    "NATURE": [
        "what would happen if all trees disappeared",
        "how are diamonds actually formed",
        "why do volcanoes erupt explained",
        "what is inside the earth right now",
        "how lightning actually works science",
        "why is the sky blue really explained",
        "what causes earthquakes science",
        "what happens when a star dies",
    ],
    "GEOGRAPHY": [
        "why is the dead sea so salty",
        "what is hidden under antarctica ice",
        "deepest place on earth explained",
        "why is the bermuda triangle dangerous",
        "what is at the bottom of the mariana trench",
        "why do some countries have no rain",
        "how deep do caves actually go",
        "what is the most isolated place on earth",
    ],
    "OCEAN": [
        "how deep is the ocean really",
        "what lives at the bottom of the ocean",
        "deepest sea creatures ever discovered",
        "why is the ocean so dark explained",
        "what is in the mariana trench really",
        "why is the ocean salty science",
        "how does bioluminescence work in ocean",
        "scariest deep sea facts",
    ],
    "CULTURE": [
        "why do humans need religion explained",
        "ancient rituals science cannot explain",
        "what ancient civilizations got right",
        "why do all cultures have the same myths",
        "lost civilizations that nobody can explain",
        "ancient practices that still work today",
        "why humans create art science",
        "what ancient egyptians actually believed",
    ],
    "TECHNOLOGY": [
        "how does artificial intelligence actually work",
        "what will the world look like in 100 years",
        "how does the internet physically work",
        "why computers will never be truly conscious",
        "how does gps really work explained",
        "what is quantum computing explained simply",
        "how do microchips actually work",
        "what happens to deleted data",
    ],
    "PSYCHOLOGY": [
        "why do humans feel lonely science",
        "how to stop overthinking brain science",
        "why does your brain lie to you",
        "what happens in your brain when you sleep",
        "why do humans get anxious explained",
        "how does memory actually work brain",
        "why do we feel fear science explained",
        "what makes humans different from animals brain",
    ],
    "MYTHOLOGY": [
        "were the greek gods based on real people",
        "why did ancient people believe in gods",
        "what actually inspired greek mythology",
        "mythology mysteries science cannot explain",
        "why all ancient cultures share the same myths",
        "ancient gods that may have been real",
        "what did ancient egyptians really believe",
        "mythology facts nobody taught you",
    ],
    "MEDICINE": [
        "why do we get sick explained science",
        "how does the immune system actually work",
        "what happens to your body when you die",
        "why do humans age and can we stop it",
        "how does cancer actually start in the body",
        "why do we feel pain science explained",
        "how do vaccines actually work",
        "what happens to your brain when you drink",
    ],
    "MATHEMATICS": [
        "why is math so hard for the human brain",
        "what is infinity really explained",
        "unsolved math problems that broke mathematicians",
        "why do numbers never end explained",
        "what is zero actually explained",
        "math patterns found in nature explained",
        "why 1 plus 1 is more complicated than you think",
        "impossible math problems explained simply",
    ],
    "ECONOMICS": [
        "why are some countries rich and others poor",
        "how does money actually work explained",
        "why does inflation happen explained",
        "what caused the great depression really",
        "how banks create money from nothing",
        "why do stock markets crash explained",
        "what would happen if everyone stopped spending",
        "how wealth inequality actually works",
    ],
    "PHYSICS": [
        "why can nothing travel faster than light",
        "what is dark matter really made of",
        "how does gravity actually work explained",
        "what is time really made of physics",
        "quantum physics explained simply no math",
        "what happens at absolute zero temperature",
        "why does the universe exist at all",
        "what is inside a neutron star",
    ],
}

# Keywords for mapping Google's "trending now" searches to our categories.
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "SPACE": [
        "space", "nasa", "asteroid", "planet", "star", "galaxy", "moon", "mars", "rocket",
        "comet", "cosmos", "universe", "telescope", "webb", "hubble", "orbit", "solar",
        "saturn", "jupiter", "venus", "mercury", "neptune", "uranus", "pluto", "spacecraft",
        "alien", "exoplanet", "nebula", "supernova", "black hole", "blackhole", "dark matter",
        "dark energy", "milky way", "interstellar", "cosmic", "astronaut", "iss", "launch",
        "shuttle", "probe", "voyager", "cassini", "apollo", "spacex", "starship", "eclipse",
        "meteor", "aurora", "radiation belt", "gravity wave", "gravitational", "light year",
    ],
    "SCIENCE": [
        "science", "physics", "dna", "gene", "virus", "quantum", "laser", "atom", "research",
        "biology", "chemistry", "discovery", "experiment", "laboratory", "scientist", "study",
        "found", "reveals", "new finding", "breakthrough", "molecule", "cell", "protein",
        "evolution", "fossil", "species", "genome", "crispr", "mutation", "enzyme", "bacteria",
        "microbe", "carbon", "element", "periodic table", "radiation", "nuclear", "reaction",
        "compound", "polymer", "nanotechnology", "microscope", "electron", "proton", "neutron",
        "isotope", "photosynthesis", "mitosis", "chromosome", "stem cell", "vaccine",
    ],
    "HISTORY": [
        "history", "roman", "egypt", "war", "empire", "viking", "medieval", "artifact",
        "civilization", "ancient rome", "ancient greece", "ancient egypt", "dynasty",
        "pharaoh", "pyramid", "colosseum", "gladiator", "caesar", "napoleon", "world war",
        "ww1", "ww2", "revolution", "crusade", "mongol", "ottoman", "byzantine", "aztec",
        "inca", "maya", "colonial", "slavery", "renaissance", "industrial revolution",
        "cold war", "holocaust", "samurai", "shogun", "feudal", "kingdom", "castle",
        "knight", "plague", "silk road", "explorer", "columbus", "historical", "century",
        "bc", "ad", "decade", "era", "age", "reign", "throne", "battle", "siege",
    ],
    "ANIMALS": [
        "animal", "shark", "whale", "bird", "snake", "spider", "wolf", "bear", "fish",
        "insect", "lion", "tiger", "elephant", "gorilla", "chimpanzee", "dolphin", "octopus",
        "squid", "jellyfish", "crocodile", "alligator", "eagle", "owl", "parrot", "penguin",
        "cheetah", "leopard", "jaguar", "rhino", "hippo", "giraffe", "zebra", "kangaroo",
        "koala", "platypus", "bat", "bee", "ant", "butterfly", "moth", "scorpion", "tarantula",
        "python", "cobra", "komodo", "gecko", "chameleon", "axolotl", "blobfish", "mantis",
        "creature", "predator", "prey", "wildlife", "mammal", "reptile", "amphibian",
        "endangered", "extinct", "species", "habitat", "migration", "hibernate", "venom",
    ],
    "NATURE": [
        "volcano", "earthquake", "storm", "forest", "climate", "rain", "flood", "lightning",
        "tornado", "wildfire", "hurricane", "typhoon", "cyclone", "tsunami", "avalanche",
        "landslide", "drought", "blizzard", "hailstorm", "sandstorm", "eruption", "lava",
        "glacier", "iceberg", "permafrost", "tundra", "rainforest", "jungle", "savanna",
        "prairie", "wetland", "mangrove", "ecosystem", "biodiversity", "plant", "tree",
        "flower", "fungi", "mushroom", "algae", "moss", "fern", "seed", "soil", "air",
        "atmosphere", "ozone", "greenhouse", "global warming", "carbon dioxide", "oxygen",
        "water cycle", "erosion", "tectonic", "natural disaster", "nature", "earth",
    ],
    "GEOGRAPHY": [
        "country", "river", "mountain", "island", "continent", "border", "desert", "lake",
        "geography", "map", "nation", "capital", "population", "territory", "region",
        "nile", "amazon", "mississippi", "everest", "himalaya", "andes", "alps", "sahara",
        "arctic", "antarctica", "pacific", "atlantic", "indian ocean", "arctic ocean",
        "city", "town", "village", "latitude", "longitude", "equator", "pole", "timezone",
        "culture", "flag", "currency", "language spoken", "largest", "smallest", "deepest",
        "highest", "longest", "widest", "remotest", "uninhabited", "underground", "cave",
    ],
    "OCEAN": [
        "ocean", "sea", "deep", "coral", "reef", "wave", "tsunami", "marine", "submarine",
        "underwater", "trench", "mariana", "atlantic", "pacific", "indian", "arctic", "seabed",
        "hydrothermal", "vent", "bioluminescent", "bioluminescence", "plankton", "current",
        "tide", "salinity", "pressure", "abyss", "abyssal", "zone", "benthic", "pelagic",
        "kelp", "seaweed", "sea floor", "shipwreck", "pirate", "sailors", "navigation",
        "sonar", "depth", "fathom", "coastline", "harbor", "port", "lighthouse", "whirlpool",
    ],
    "CULTURE": [
        "culture", "language", "ritual", "tradition", "tribe", "religion", "food", "festival",
        "ceremony", "custom", "myth", "folklore", "dance", "music", "art", "architecture",
        "sculpture", "painting", "literature", "poetry", "philosophy", "society", "community",
        "wedding", "funeral", "burial", "costume", "cloth", "fabric", "tattoo", "symbol",
        "writing", "alphabet", "script", "calendar", "holiday", "taboo", "superstition",
        "cuisine", "recipe", "spice", "market", "bazaar", "trade route", "cultural",
    ],
    "TECHNOLOGY": [
        "technology", "ai", "robot", "computer", "digital", "cyber", "chip", "internet",
        "software", "automation", "machine", "artificial intelligence", "chatgpt", "openai",
        "machine learning", "deep learning", "neural network", "algorithm", "code", "program",
        "semiconductor", "processor", "gpu", "quantum computer", "blockchain", "cryptocurrency",
        "bitcoin", "electric vehicle", "ev", "tesla", "drone", "3d printing", "augmented reality",
        "virtual reality", "metaverse", "5g", "satellite", "fiber optic", "data center",
        "cloud", "cybersecurity", "hack", "encryption", "smartphone", "wearable", "iot",
        "invention", "patent", "engineer", "engineering", "innovation", "tech", "startup",
    ],
    "PSYCHOLOGY": [
        "psychology", "brain", "mind", "behavior", "cognitive", "memory", "emotion",
        "perception", "mental", "consciousness", "subconscious", "unconscious", "dream",
        "sleep", "anxiety", "depression", "phobia", "trauma", "therapy", "psychiatry",
        "neuroscience", "neuron", "synapse", "dopamine", "serotonin", "cortisol", "hormone",
        "addiction", "habit", "motivation", "decision", "bias", "illusion", "hallucination",
        "personality", "introvert", "extrovert", "iq", "intelligence", "learning", "focus",
        "attention", "stress", "placebo", "hypnosis", "meditation", "mindfulness", "social",
    ],
    "MYTHOLOGY": [
        "myth", "legend", "god", "folklore", "deity", "hero", "dragon", "oracle",
        "zeus", "odin", "thor", "poseidon", "hades", "apollo", "athena", "hercules",
        "achilles", "odyssey", "iliad", "norse", "greek", "roman gods", "egyptian gods",
        "anubis", "ra", "osiris", "isis", "vishnu", "shiva", "brahma", "krishna",
        "aztec gods", "mayan gods", "celtic", "merlin", "arthur", "camelot", "excalibur",
        "beowulf", "gilgamesh", "prometheus", "medusa", "minotaur", "cyclops", "titan",
        "olympus", "valhalla", "underworld", "tartarus", "elysium", "sphinx", "chimera",
        "supernatural", "immortal", "demigod", "prophecy", "oracle", "curse", "relic",
    ],
    "MEDICINE": [
        "medical", "doctor", "surgery", "disease", "body", "organ", "health", "hospital",
        "treatment", "cure", "drug", "medicine", "anatomy", "heart", "lung", "liver",
        "kidney", "brain", "blood", "bone", "muscle", "nerve", "skin", "immune", "cancer",
        "tumor", "diabetes", "alzheimer", "parkinson", "dementia", "stroke", "infection",
        "antibiotic", "vaccine", "pandemic", "epidemic", "symptom", "diagnosis", "therapy",
        "clinical", "trial", "pharmaceutical", "pill", "dose", "patient", "surgeon",
        "transplant", "prosthetic", "stem cell", "gene therapy", "mri", "xray", "ct scan",
        "microscopy", "autopsy", "pathology", "toxin", "poison", "antidote", "healing",
    ],
    "MATHEMATICS": [
        "math", "number", "equation", "theorem", "infinity", "prime", "geometry", "calculus",
        "algorithm", "statistics", "algebra", "trigonometry", "probability", "logic",
        "proof", "formula", "pi", "fibonacci", "golden ratio", "fractal", "topology",
        "matrix", "vector", "graph", "set theory", "number theory", "cryptography",
        "cipher", "code", "pattern", "sequence", "series", "limit", "derivative",
        "integral", "polynomial", "exponential", "logarithm", "binary", "zero", "negative",
        "imaginary number", "complex number", "chaos theory", "game theory", "symmetry",
    ],
    "ECONOMICS": [
        "economy", "money", "wealth", "market", "trade", "bank", "financial", "currency",
        "stock", "investment", "inflation", "recession", "gdp", "poverty", "rich", "billionaire",
        "millionaire", "tax", "debt", "deficit", "surplus", "budget", "wage", "salary",
        "unemployment", "labor", "supply", "demand", "capitalism", "socialism", "communism",
        "monopoly", "corporation", "startup", "venture", "profit", "loss", "interest rate",
        "federal reserve", "imf", "world bank", "globalization", "import", "export",
        "tariff", "sanction", "oil price", "gold", "silver", "commodity", "hedge fund",
        "wall street", "nasdaq", "dow jones", "forex", "real estate", "housing market",
    ],
    "PHYSICS": [
        "physics", "quantum", "gravity", "relativity", "energy", "force", "particle",
        "wave", "electromagnetic", "thermodynamics", "speed of light", "time dilation",
        "black hole", "wormhole", "string theory", "dark matter", "dark energy", "higgs",
        "boson", "hadron", "collider", "cern", "plasma", "fusion", "fission", "reactor",
        "nuclear", "radioactive", "half life", "entropy", "magnetism", "electric field",
        "photon", "electron", "neutron", "proton", "quark", "lepton", "antimatter",
        "superconductor", "laser", "optics", "refraction", "diffraction", "interference",
        "doppler", "sonic", "ultrasound", "infrared", "ultraviolet", "x-ray", "gamma",
    ],
}

_SEEDS: dict[str, list[str]] = {
    "SPACE": [
        "black holes", "neutron stars", "the true scale of the universe",
        "dark matter mystery", "the speed of light limits",
        "Jupiter's storms bigger than Earth", "Saturn's rings composition",
        "habitable exoplanets", "what happened before the Big Bang",
        "Mars has the tallest volcano in the solar system",
        "a day on Venus is longer than its year",
        "the sun loses 4 million tons per second", "pulsars",
    ],
    "SCIENCE": [
        "quantum entanglement and teleportation", "DNA stores data like a hard drive",
        "how human memory actually works", "electricity travels at near light speed",
        "nuclear fusion could power civilization forever", "why humans dream",
        "how antibiotics are becoming useless", "CRISPR can rewrite life",
        "time moves slower near heavy objects", "magnets and quantum mechanics",
        "fire is not actually a solid liquid or gas", "the laws of thermodynamics",
    ],
    "HISTORY": [
        "ancient Egypt pyramid construction methods",
        "why the Roman Empire really collapsed",
        "the Black Death changed Europe forever",
        "Genghis Khan's empire was larger than any in history",
        "the Library of Alexandria held half a million scrolls",
        "ancient Greeks discovered the Earth was round in 240 BC",
        "writing was invented to track beer supplies",
        "the Industrial Revolution happened in 50 years",
        "Rome had a population of 1 million before London",
        "Vikings discovered America 500 years before Columbus",
        "the Silk Road spread religion and plague simultaneously",
    ],
    "ANIMALS": [
        "octopuses have three hearts and blue blood",
        "animal migration covering thousands of miles",
        "the mantis shrimp can punch at bullet speed",
        "bioluminescent creatures light up the deep ocean",
        "crows can recognise and remember human faces",
        "dolphins call each other by name",
        "tardigrades can survive in outer space",
        "the immortal jellyfish reverts to a younger state",
        "ants have been farming for 50 million years",
        "elephants are the only animals that hold funerals",
        "whales communicate across entire ocean basins",
    ],
    "NATURE": [
        "how volcanoes create new land",
        "the Amazon produces 20 percent of Earth's oxygen",
        "the Northern Lights are caused by solar wind",
        "lightning strikes Earth 100 times per second",
        "coral reefs support 25 percent of all marine life",
        "some caves have ecosystems that evolved in total darkness",
        "a single storm can release nuclear bomb levels of energy",
        "the Sahara was a lush jungle 10000 years ago",
        "permafrost holds twice the carbon in our atmosphere",
        "fire needs living ecosystems to be able to survive",
        "tidal forces are slowly moving the Moon away from Earth",
    ],
    "GEOGRAPHY": [
        "a point on the equator moves 1670 km per hour",
        "the Mariana Trench is deeper than Everest is tall",
        "Russia spans 11 time zones",
        "Australia is wider than the Moon",
        "there is a place where four countries meet at one point",
        "Finland has more lakes than any country on Earth",
        "Canada has more lakes than the rest of the world combined",
        "there are countries completely surrounded by other countries",
        "the world's highest navigable lake is above the clouds",
        "some borders are drawn with mathematical precision",
        "Brazil was once the capital of the Portuguese Empire",
    ],
    "OCEAN": [
        "the Mariana Trench pressure would crush a submarine instantly",
        "ocean currents act as a global heating system",
        "bioluminescent bays glow bright blue at night",
        "underwater volcanoes outnumber land volcanoes",
        "ocean dead zones are growing every decade",
        "90 percent of all life on Earth lives in the ocean",
        "the Pacific garbage patch is twice the size of Texas",
        "the ocean floor has mountains taller than Everest",
        "waves in the Southern Ocean circle the globe non-stop",
        "there are underwater waterfalls larger than Niagara",
        "sea ice in Antarctica is thicker than the Eiffel Tower is tall",
    ],
    "CULTURE": [
        "ancient Sumerian is the oldest written language ever found",
        "the most spoken language in 3000 BC was Sumerian",
        "ancient Romans used crushed mouse brains as toothpaste",
        "Göbekli Tepe is 6000 years older than Stonehenge",
        "the ancient trade route connected China to Rome",
        "half the world's languages will be extinct in 100 years",
        "ancient Egyptians used honey as medicine and it still works",
        "traditional wayfinding could navigate the Pacific without instruments",
        "Jericho is the oldest continuously inhabited city",
        "the Colosseum could flood for mock sea battles",
        "ancient Persians debated sober then drunk to double-check decisions",
    ],
    "TECHNOLOGY": [
        "AI is now better than doctors at detecting cancer",
        "the internet weighs the same as a strawberry",
        "a modern smartphone has more power than NASA in 1969",
        "quantum computers can break any encryption instantly",
        "robots are already replacing 85 million jobs worldwide",
        "the first computer bug was a real insect",
        "we produce more data every day than in all of human history before 2003",
        "self-healing materials can repair themselves like skin",
        "brain-computer interfaces let paralyzed people type with thoughts",
        "lithium batteries were accidentally discovered",
        "fiber optic cables carry data at the speed of light",
    ],
    "PSYCHOLOGY": [
        "the human brain cannot tell the difference between real and imagined",
        "you make 35000 decisions every single day without knowing",
        "memories are reconstructed differently every time you recall them",
        "the bystander effect means more people means less help",
        "sleep deprivation creates the same symptoms as being drunk",
        "the placebo effect can work even when you know it is a placebo",
        "humans are the only animals that cry from emotion",
        "decision fatigue causes worse choices later in the day",
        "color affects mood and behavior more than any other visual stimulus",
        "fear and excitement produce identical physiological responses",
        "multitasking reduces productivity by 40 percent",
    ],
    "MYTHOLOGY": [
        "the myth of Atlantis may be based on a real sunken island",
        "Norse mythology predicted the internet with the world tree Yggdrasil",
        "ancient Greek gods were based on real astronomical observations",
        "the Trojan War was proven real by archaeology in 1870",
        "dragons appear in every ancient culture independently",
        "the myth of the Minotaur may be based on a real maze in Crete",
        "Hercules was based on a real Mycenaean king",
        "ancient Egyptians believed the heart not the brain held intelligence",
        "the flood myth appears in over 200 independent cultures worldwide",
        "Medusa was originally a protector goddess not a monster",
        "the myth of werewolves may have originated from a real medical condition",
    ],
    "MEDICINE": [
        "the human body replaces itself completely every 7 to 10 years",
        "penicillin was discovered accidentally by a messy laboratory",
        "surgeons used to operate without washing their hands",
        "the appendix is not actually useless — it stores good bacteria",
        "your gut has more neurons than your spinal cord",
        "aspirin was used for 70 years before anyone understood how it worked",
        "the placenta is the only temporary organ the human body grows",
        "leeches are still used in modern surgery",
        "the human immune system destroys over a billion cancer cells per day",
        "blood types were only discovered in 1901",
        "laughing strengthens the immune system as much as exercise",
    ],
    "MATHEMATICS": [
        "infinity comes in different sizes — some infinities are bigger than others",
        "the number zero was invented and almost banned",
        "prime numbers are used to protect every password on earth",
        "a mathematical proof took 358 years to solve",
        "the Fibonacci sequence appears in every living thing on earth",
        "there are more possible chess games than atoms in the universe",
        "mathematicians proved there are problems computers can never solve",
        "pi contains every number sequence that will ever exist",
        "the Monty Hall problem defies human intuition completely",
        "a single equation predicted both nuclear bombs and GPS satellites",
        "topology proved a coffee cup and a donut are the same shape",
    ],
    "ECONOMICS": [
        "the world's 8 richest people own as much as the poorest 3.5 billion",
        "money was invented because barter never actually worked",
        "the 2008 financial crisis was predicted by one man years before",
        "diamonds are not rare — they are artificially scarce by design",
        "the economy of the underground black market rivals real countries",
        "ancient Rome had inflation so bad it collapsed the currency",
        "the stock market crashes every 7 to 10 years with mathematical precision",
        "a single tweet can move global markets by billions in seconds",
        "banana republics were literally created by a single fruit company",
        "Viking economics were more sophisticated than medieval Europe",
        "the tulip mania of 1637 was the world's first financial bubble",
    ],
    "PHYSICS": [
        "time actually moves slower for objects in motion — and we proved it",
        "everything solid is actually 99.9 percent empty space",
        "light behaves differently when observed than when not observed",
        "quantum particles can be in two places at once",
        "the double slit experiment broke our understanding of reality",
        "a neutron star teaspoon weighs a billion tonnes",
        "black holes evaporate over trillions of years through Hawking radiation",
        "the strong nuclear force is the most powerful force in the universe",
        "entangled particles communicate faster than light — Einstein called it spooky",
        "the universe has no center and no edge",
        "time travel into the future is physically possible and proven",
    ],
}

_GROQ_URL   = "https://api.groq.com/openai/v1/chat/completions"
_GROQ_MODEL = os.getenv("GROQ_MODEL", "")


# ── Public entry point ────────────────────────────────────────────────────────


def _check_news_trigger(logs_dir: Path) -> dict | None:
    """Pick up news trigger if available and not yet used today."""
    try:
        path = logs_dir / "news_trigger.json"
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        today = datetime.utcnow().date().isoformat()
        if data.get("date") == today and not data.get("used", False):
            topic = data.get("topic")
            if topic:
                # Mark as used
                data["used"] = True
                path.write_text(json.dumps(data, indent=2))
                log.info("News trigger picked up: %s", topic["title"][:70])
                return topic
    except Exception as exc:
        log.debug("News trigger check: %s", exc)
    return None


# ── AI & Technology bonus video ───────────────────────────────────────────────
# Reliable AI/tech news RSS feeds — ordered by AI-specificity.
# The bonus video always covers current AI & Technology news (uploaded daily).
_AI_TECH_RSS_FEEDS = [
    "https://techcrunch.com/category/artificial-intelligence/feed/",
    "https://venturebeat.com/category/ai/feed/",
    "https://www.technologyreview.com/feed/",
    "https://www.wired.com/feed/category/artificial-intelligence/latest/rss.xml",
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://www.theverge.com/rss/index.xml",
    "https://zdnet.com/topic/artificial-intelligence/rss.xml",
    "https://feeds.feedburner.com/TechCrunch",
    "https://www.engadget.com/rss.xml",
    "https://spectrum.ieee.org/feeds/feed.rss",
]

# Keywords that mark a story as AI/technology (for filtering general tech feeds)
_AI_KEYWORDS = {
    "ai", "artificial intelligence", "machine learning", "chatgpt", "gpt", "llm",
    "openai", "google gemini", "claude", "anthropic", "deepmind", "meta ai",
    "robot", "automation", "neural", "deep learning", "generative ai", "gen ai",
    "large language model", "computer vision", "self-driving", "autonomous",
    "chip", "semiconductor", "nvidia", "quantum", "cybersecurity", "drone",
    "tech", "software", "algorithm", "data center", "cloud computing", "apple",
    "microsoft", "google", "samsung", "intel", "amd", "spacex", "tesla",
}


def _strip_html(text: str) -> str:
    """Remove HTML tags and decode basic entities."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&nbsp;", " ").replace("&#39;", "'").replace("&quot;", '"')
    return " ".join(text.split())


def _fetch_ai_tech_news_items() -> list[tuple[str, str, str]]:
    """
    Fetch recent AI & Technology headlines from RSS feeds.
    Returns list of (title, description, link) — most recent first.
    Filters to items that are genuinely about AI or technology.
    """
    import xml.etree.ElementTree as ET

    items: list[tuple[str, str, str]] = []

    for feed_url in _AI_TECH_RSS_FEEDS:
        try:
            r = requests.get(
                feed_url,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0 (compatible; Visionary Minds/1.0)"},
            )
            if not r.ok:
                continue
            root = ET.fromstring(r.content)

            # RSS 2.0 format
            channel = root.find("channel")
            if channel is not None:
                for item in channel.findall("item")[:8]:
                    title = _strip_html(item.findtext("title", "")).strip()
                    desc  = _strip_html(item.findtext("description", "")).strip()[:400]
                    link  = item.findtext("link", "").strip()
                    if title and len(title) > 15:
                        items.append((title, desc, link))
                continue

            # Atom format
            ns = "http://www.w3.org/2005/Atom"
            for entry in root.findall(f"{{{ns}}}entry")[:8]:
                title   = _strip_html(entry.findtext(f"{{{ns}}}title", "")).strip()
                summary = _strip_html(entry.findtext(f"{{{ns}}}summary", "")).strip()[:400]
                link_el = entry.find(f"{{{ns}}}link")
                link    = link_el.get("href", "") if link_el is not None else ""
                if title and len(title) > 15:
                    items.append((title, summary, link))

        except Exception as exc:
            log.debug("AI/tech RSS feed '%s': %s", feed_url[:50], exc)

    log.info("Bonus: fetched %d AI/tech news items from %d feeds",
             len(items), len(_AI_TECH_RSS_FEEDS))
    return items


def _is_real_ai_news(title: str, description: str, key: str) -> bool:
    """
    Verify this is real, factual AI/tech news (not opinion, satire, or rumour).
    Uses a fast Groq call with strict JSON output. Defaults to True if check fails.
    """
    title_lower = title.lower()

    # Instant heuristic rejections (no API call needed)
    skip_signals = [
        "opinion:", "editorial:", "satire", "parody", "rumor", "allegedly",
        "unverified", "report:", "exclusive:", "breaking:", "sponsored",
    ]
    if any(s in title_lower for s in skip_signals):
        return False

    # Keep items that mention at least one AI/tech keyword
    has_kw = any(kw in title_lower or kw in description.lower() for kw in _AI_KEYWORDS)
    if not has_kw:
        log.debug("Bonus: no AI/tech keyword in '%s' — skipping", title[:50])
        return False

    if not key:
        return True

    try:
        r = quota_post(
            _GROQ_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": _GROQ_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You verify if a tech news headline describes a real, factual "
                            "AI or technology development — not pure opinion, satire, or "
                            "unverified rumour. Respond ONLY with valid JSON: "
                            "{\"real\": true/false}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Title: {title}\nSummary: {description[:200]}",
                    },
                ],
                "temperature": 0,
                "max_tokens":  20,
            },
            timeout=10,
        )
        if r.ok:
            raw = r.json()["choices"][0]["message"]["content"].strip()
            m   = re.search(r'\{.*\}', raw, re.DOTALL)
            if m:
                return json.loads(m.group()).get("real", True)
    except Exception as exc:
        log.debug("AI news verify: %s", exc)
    return True


def _ai_news_to_video_topic(news_title: str, news_desc: str, key: str) -> "dict | None":
    """
    Convert a real AI/tech news item into a Visionary Minds YouTube video topic.
    Focuses on what this means for regular people (not just reporting the headline).
    """
    if not key:
        return None
    try:
        r = quota_post(
            _GROQ_URL,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": _GROQ_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You convert real AI & technology news into educational YouTube "
                            "video topics for Visionary Minds. The video explains what the "
                            "development MEANS for regular people — not just the headline. "
                            "Focus on: what is it, how does it actually work, why does it "
                            "matter to everyday life, what does it change.\n"
                            "RULES:\n"
                            "1. Title under 70 chars, ends with 1 emoji, no banned words "
                            "(shocking/amazing/unbelievable/nobody told you).\n"
                            "2. Title must be searchable — use the actual technology name.\n"
                            "3. Description: 2 sentences, what it does + real-world impact.\n"
                            "Return ONLY valid JSON (no markdown): "
                            "{\"title\": \"...\", \"description\": \"...\"}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"News headline: {news_title}\n"
                            f"News summary: {news_desc}\n\n"
                            "Create a Visionary Minds YouTube video topic. Use the actual "
                            "technology/product name in the title. Explain the real impact."
                        ),
                    },
                ],
                "temperature": 0.70,
                "max_tokens":  200,
            },
            timeout=20,
        )
        if r.ok:
            raw = r.json()["choices"][0]["message"]["content"].strip()
            m   = re.search(r'\{.*\}', raw, re.DOTALL)
            if m:
                data  = json.loads(m.group())
                title = data.get("title", "").strip()
                desc  = data.get("description", "").strip()
                if title and len(title) >= 10:
                    return {
                        "title":             title[:200],
                        "description":       desc[:500],
                        "intent":            "TECHNOLOGY",
                        "source":            "AITechRSS",
                        "published_at":      datetime.utcnow().isoformat(),
                        "article_url":       "",
                        "seed":              news_title[:100],
                        "trend_hint":        "",
                        "novelty_score":     70,
                        "curiosity_score":   65,
                        "saturation":        "pass",
                        "viral_score":       68.0,
                        "performance_score": 65.0,
                    }
    except Exception as exc:
        log.debug("_ai_news_to_video_topic: %s", exc)
    return None


def select_bonus_topic(logs_dir: Path) -> dict | None:
    """
    DAILY bonus video — always AI & Technology current news.
    Runs every day at 00:00 UTC (7 PM ET). No score threshold.
    Just verifies the news is real — no trending requirement.

    Priority:
      1. Existing news trigger (if already saved by news_monitor today)
      2. Latest AI/tech RSS headlines — verified real, turned into video topic
      3. Groq-generated fresh AI/tech topic (when RSS unavailable)
    """
    full_history = _load_full_history(logs_dir)
    groq_key     = next(
        (k for k in [os.getenv("GROQ_API_KEY_1", "").strip(),
                     os.getenv("GROQ_API_KEY_2", "").strip(),
                     os.getenv("GROQ_API_KEY_3", "").strip(),
                     os.getenv("GROQ_API_KEY_4", "").strip()] if k),
        None,
    )

    # Priority 1: News trigger saved by the hourly news_monitor (if present today)
    news_topic = _check_news_trigger(logs_dir)
    if news_topic:
        log.info("Bonus: existing trigger used → %s", news_topic["title"][:70])
        return news_topic

    # Priority 2: Fetch today's real AI & Technology news from RSS feeds
    news_items = _fetch_ai_tech_news_items()
    for title, description, link in news_items:
        if _is_duplicate(title, full_history):
            log.debug("Bonus: duplicate skip '%s'", title[:50])
            continue
        if not _is_real_ai_news(title, description, groq_key):
            log.debug("Bonus: fake/opinion filter '%s'", title[:50])
            continue
        topic = _ai_news_to_video_topic(title, description, groq_key)
        if topic:
            topic["article_url"] = link
            log.info("Bonus AI/tech topic from RSS: %s", topic["title"][:70])
            return topic

    # Priority 3: RSS unavailable — Groq generates fresh AI/tech topic
    log.warning("Bonus: RSS fetch failed — generating fresh AI/tech topic via Groq")
    ai_seeds = [
        "artificial intelligence", "large language model", "robotics",
        "computer vision", "autonomous vehicles", "quantum computing",
        "cybersecurity", "generative ai", "semiconductor technology",
        "neural network", "machine learning breakthrough",
    ]
    random.shuffle(ai_seeds)
    for seed in ai_seeds[:6]:
        topic = _build_topic("TECHNOLOGY", seed, full_history, "latest AI developments")
        if topic:
            topic["source"] = "AITechFallback"
            log.info("Bonus fallback topic: %s", topic["title"][:70])
            return topic

    log.error("Bonus: all topic sources failed")
    return None



def _select_evidence(seed, extract):
    """Select complete, relevant sentences within a bounded budget."""
    import re

    stop = set(
        "what would happen if all the a an is are do does "
        "how why really explained of in to and for".split()
    )

    terms = set(re.findall(r"[a-z]+", seed.lower())) - stop

    if "tree" in seed.lower():
        terms.update({
            "trees", "forest", "carbon", "habitat",
            "photosynthesis", "ecosystem", "oxygen"
        })
    elif "sun" in seed.lower():
        terms.update({
            "light", "gravity", "earth", "orbit",
            "radiation", "energy"
        })
    elif "dream" in seed.lower():
        terms.update({
            "sleep", "brain", "memory", "theory",
            "function", "rem"
        })

    def normalize_word(word):
        if len(word) > 4 and word.endswith("ies"):
            return word[:-3] + "y"
        if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            return word[:-1]
        return word

    terms = {normalize_word(word) for word in terms}

    sentences = re.split(
        r"(?<=[.!?])\s+",
        " ".join(extract.split())
    )

    ranked = []
    earth_volcano = bool(re.search(r"\bvolcan(?:o|oes|ic)\b", seed, re.I)) and not re.search(r"\b(mars|venus|io|jupiter|moon|solar system|planet)\b", seed, re.I)
    if earth_volcano:
        terms.update({"magma", "lava", "tectonic", "pressure", "eruption", "gas"})

    for index, sentence in enumerate(sentences):
        if earth_volcano and re.search(r"\b(io|jupiter|mars|venus|moon|planetary|extraterrestrial|solar system|sulfur dioxide)\b", sentence, re.I):
            continue
        if earth_volcano and re.match(r"^(it|they|these|those|its|their|this|such)\b", sentence, re.I):
            continue
        if not 45 <= len(sentence) <= 550:
            continue

        words = {
            normalize_word(word)
            for word in re.findall(r"[a-z]+", sentence.lower())
        }
        score = len(words & terms)

        if score:
            ranked.append((score, index, sentence))

    ranked.sort(key=lambda x: (-x[0], x[1]))

    selected = []
    size = 0

    for score, index, sentence in ranked:
        if size + len(sentence) + 1 > 1800:
            continue

        selected.append((index, sentence))
        size += len(sentence) + 1

    if len(selected) < 3:
        return ""

    selected.sort()
    return " ".join(text for _, text in selected)


def _recent_attempts(logs_dir):
    path = logs_dir / "topic_attempts.json"
    if not path.exists():
        return {}

    data = json.loads(path.read_text(encoding="utf-8"))
    now = time.time()

    return {
        key: value for key, value in data.items()
        if now - float(value) < 86400
    }


def _remember_attempt(logs_dir, seed):
    path = logs_dir / "topic_attempts.json"
    data = _recent_attempts(logs_dir)
    data[" ".join(seed.lower().split())] = time.time()

    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(path)


def select_topic(logs_dir: Path) -> dict | None:
    """Rank candidates locally before spending AI quota."""

    full_history = _load_full_history(logs_dir)

    allowed = ("OCEAN", "SPACE", "SCIENCE", "NATURE", "ANIMALS")

    override = os.getenv("INTENT_OVERRIDE", "").strip().upper()

    if override and override not in CATEGORIES:
        log.warning("Invalid category override: %s", override)
        override = ""

    if override:
        allowed = (override,)

    candidates = []
    seen = set()
    recent_attempts = _recent_attempts(logs_dir)

    def add(category, seed, score, source):
        if category not in allowed or not seed:
            return

        seed = str(seed).strip()
        normalized = " ".join(seed.lower().split())

        if normalized.startswith(("what would happen if", "what happens if")):
            return

        if normalized in seen or normalized in recent_attempts:
            return

        if _is_duplicate(seed, full_history):
            return

        for item in full_history:
            old_seed = " ".join(
                str(item.get("seed", "")).lower().split()
            )

            if old_seed and old_seed == normalized:
                return

        seen.add(normalized)

        candidates.append(
            (float(score), category, seed, source)
        )

    if not override:
        autocomplete = _fetch_autocomplete_seeds()

        for category, items in autocomplete.items():
            for phrase, score in items[:3]:
                add(
                    category,
                    phrase,
                    200 + float(score),
                    "YouTubeSearch"
                )

        trending = _fetch_youtube_trending()

        for category, items in trending.items():
            if category not in allowed:
                continue

            trend_score = max(
                (float(score) for _, score in items),
                default=0
            )

            for seed in _SEEDS.get(category, []):
                add(
                    category,
                    seed,
                    100 + trend_score,
                    "YouTubeTrending+BroadSeed"
                )

    for category in allowed:
        for seed in _SEEDS.get(category, []):
            add(
                category,
                seed,
                50,
                "IntentOverride" if override else "CuratedSeed"
            )

    candidates.sort(key=lambda item: item[0], reverse=True)

    log.info(
        "LOCAL TOPIC RANKING: %d unique candidates",
        len(candidates)
    )


    attempts = 0
    qualified = []

    # Prefer different categories without increasing AI usage.
    first_by_category = []
    remaining = []
    categories_seen = set()

    for item in candidates:
        category = item[1]

        if category not in categories_seen:
            first_by_category.append(item)
            categories_seen.add(category)
        else:
            remaining.append(item)

    ranked = first_by_category + remaining

    for score, category, seed, source in ranked[:30]:

        if attempts >= 3:
            break

        evidence = _wikipedia_verify(seed)

        if not evidence:
            continue

        attempts += 1
        _remember_attempt(logs_dir, seed)

        log.info(
            "TOPIC AI ATTEMPT %d/3: [%s] %s",
            attempts, category, seed[:80]
        )

        topic = _build_topic(
            category,
            seed,
            full_history,
            "",
            is_search_phrase=True, evidence=evidence
        )

        if not topic:
            continue

        topic["source"] = source

        if source == "YouTubeSearch":
            topic["search_query"] = seed

        # Ranking signals are heuristic, not predicted views.
        demand = (
            85 if source == "YouTubeSearch"
            else 65 if source == "YouTubeTrending+BroadSeed"
            else 50
        )

        curiosity = float(topic.get("curiosity_score", 0))

        performance = max(
            0,
            min(100, float(topic.get("performance_score", 50)))
        )

        competition = {
            "pass": 80,
            "penalty": 50,
            "reject": 25
        }.get(topic.get("saturation"), 50)

        opportunity = (
            0.35 * demand
            + 0.35 * (100 if source == "YouTubeSearch" else 75)
            + 0.15 * performance
            + 0.15 * competition
        )

        topic["opportunity_score"] = round(opportunity, 1)

        qualified.append(topic)

        log.info(
            "QUALIFIED CANDIDATE: score=%.1f title=%s",
            opportunity, topic["title"][:80]
        )

    if not qualified:
        log.warning(
            "No qualified topic within safe AI budget (%d/3)",
            attempts
        )
        return None

    best = max(
        qualified,
        key=lambda item: item["opportunity_score"]
    )

    log.info(
        "TOPIC SELECTED: %s | score=%.1f | candidates=%d | AI attempts=%d",
        best["title"],
        best["opportunity_score"],
        len(qualified),
        attempts
    )

    return best


# ── Algorithm 1 — Trending Topic Arbitrage ────────────────────────────────────

def _fetch_trending_seeds(logs_dir: Path) -> dict[str, list[tuple[str, float]]]:
    """
    Returns {category: [(fact_topic, score), ...]} from current science/facts RSS feeds.
    Replaces Google Trends (celebrity/sports noise) with real educational fact sources:
    NASA, ScienceDaily, LiveScience, Space.com, BBC Science, PhysOrg, etc.
    Results cached for _TREND_CACHE_TTL_HOURS to avoid repeat fetches.
    """
    cached = _load_trend_cache(logs_dir)
    if cached:
        log.info("Trend cache hit — skipping facts RSS fetch")
        return {cat: [tuple(x) for x in v] for cat, v in cached.items()}

    results: dict[str, list[tuple[str, float]]] = {cat: [] for cat in CATEGORIES}

    # Current science/facts RSS feeds — free, no auth, always educational content
    _FACTS_RSS = [
        ("NASA",        "https://www.nasa.gov/rss/dyn/breaking_news.rss"),
        ("ScienceDaily","https://www.sciencedaily.com/rss/all.xml"),
        ("LiveScience", "https://www.livescience.com/feeds/all"),
        ("Space",       "https://www.space.com/feeds/all"),
        ("PhysOrg",     "https://phys.org/rss-feed/"),
        ("BBCSci",      "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("NewSci",      "https://www.newscientist.com/feed/home/"),
        ("EarthSky",    "https://earthsky.org/feed"),
        ("NatGeo",      "https://www.nationalgeographic.com/pages/topic/rss"),
        ("Smithsonian", "https://www.smithsonianmag.com/rss/latest_articles/"),
    ]

    import xml.etree.ElementTree as ET
    seen_titles: dict[str, int]   = {}   # title → feed count (cross-feed = stronger)
    best_position: dict[str, int] = {}   # title → lowest (best) position seen

    for feed_name, url in _FACTS_RSS:
        try:
            r = requests.get(url, timeout=12,
                             headers={"User-Agent": "Mozilla/5.0"})
            if not r.ok:
                log.debug("Facts RSS [%s]: HTTP %d", feed_name, r.status_code)
                continue
            root  = ET.fromstring(r.content)
            items = root.findall(".//item")[:20]
            for pos, item in enumerate(items):
                title = (item.findtext("title") or "").strip().lower()
                desc  = (item.findtext("description") or "")[:200].lower()
                text  = f"{title} {desc}"
                if not title or len(title) < 10:
                    continue
                seen_titles[text] = seen_titles.get(text, 0) + 1
                if text not in best_position or pos < best_position[text]:
                    best_position[text] = pos
            log.debug("Facts RSS [%s]: %d items", feed_name, len(items))
        except Exception as exc:
            log.debug("Facts RSS [%s]: %s", feed_name, exc)

    # Score: 95 base + 45 per extra feed + rank bonus (50 → 0 over 20 positions)
    for text, count in seen_titles.items():
        pos        = best_position.get(text, 19)
        rank_bonus = max(0.0, 50.0 * (1.0 - pos / 19.0))
        score      = 95.0 + 45.0 * (count - 1) + rank_bonus
        for cat, keywords in _CATEGORY_KEYWORDS.items():
            if any(kw in text for kw in keywords):
                results[cat].append((text[:120], score))
                break

    cross_feed = sum(1 for c in seen_titles.values() if c > 1)
    total_mapped = sum(len(v) for v in results.values())
    log.info("Facts RSS: %d topics (%d cross-feed) mapped across categories",
             total_mapped, cross_feed)

    _save_trend_cache(logs_dir, {cat: list(v) for cat, v in results.items()})
    log.info("Current facts RSS: %d topics fetched across %d categories",
             total_mapped, len(CATEGORIES))

    return results


def _rank_seeds(cat: str, trending: list[tuple[str, float]],
                autocomplete: list[tuple[str, float]] | None = None) -> list[str]:
    """Trending + autocomplete seeds (score-ranked) prepended to shuffled static seeds."""
    all_dynamic = trending + (autocomplete or [])
    ranked      = [t for t, _ in sorted(all_dynamic, key=lambda x: x[1], reverse=True)]
    static      = _SEEDS[cat].copy()
    random.shuffle(static)
    seen        = {t.lower() for t in ranked}
    static      = [s for s in static if s.lower() not in seen]
    return ranked + static


def _load_trend_cache(logs_dir: Path) -> dict:
    try:
        path = logs_dir / "trend_cache.json"
        if not path.exists():
            return {}
        data       = json.loads(path.read_text())
        cached_at  = datetime.fromisoformat(data.get("cached_at", "2000-01-01"))
        age_hours  = (datetime.utcnow() - cached_at).total_seconds() / 3600
        if age_hours > _TREND_CACHE_TTL_HOURS:
            return {}
        return data.get("trends", {})
    except Exception:
        return {}


def _save_trend_cache(logs_dir: Path, trends: dict) -> None:
    try:
        path = logs_dir / "trend_cache.json"
        path.write_text(json.dumps({
            "cached_at": datetime.utcnow().isoformat(),
            "trends":    trends,
        }))
    except Exception:
        pass


# ── Algorithm: YouTube Autocomplete Keyword Mining ────────────────────────────

_AUTOCOMPLETE_URL = "https://suggestqueries.google.com/complete/search"

def _fetch_autocomplete_seeds() -> dict[str, list[tuple[str, float]]]:
    """
    Queries YouTube's public autocomplete API for each category using multiple
    search terms per category. Returns real-time search demand — exactly what
    people are typing into YouTube right now.

    Scoring: position 0 = 95 pts, position 1 = 85, ..., decaying by 10 per slot.
    Multiple queries per category are merged; duplicates deduplicated by keeping
    the highest score. Results sorted by score descending.
    """
    results: dict[str, list[tuple[str, float]]] = {cat: [] for cat in CATEGORIES}

    for cat in CATEGORIES:
        queries   = _CATEGORY_SEARCH_TERMS.get(cat, [])
        seen: dict[str, float] = {}

        for query in queries:
            try:
                r = requests.get(
                    _AUTOCOMPLETE_URL,
                    params={"ds": "yt", "client": "firefox", "q": query, "hl": "en"},
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                    timeout=8,
                )
                if r.ok:
                    data        = r.json()
                    suggestions = data[1] if len(data) > 1 else []
                    for i, suggestion in enumerate(suggestions[:9]):
                        phrase = str(suggestion).strip()
                        score  = max(95.0 - i * 10.0, 5.0)
                        if phrase not in seen or seen[phrase] < score:
                            seen[phrase] = score
            except Exception as exc:
                log.debug("Autocomplete [%s] '%s': %s", cat, query[:30], exc)
            time.sleep(0.2)

        results[cat] = sorted(seen.items(), key=lambda x: x[1], reverse=True)
        log.debug("Autocomplete [%s]: %d unique suggestions", cat, len(results[cat]))

    total = sum(len(v) for v in results.values())
    log.info("Autocomplete: %d live search suggestions across all categories", total)
    return results


# ── Algorithm: YouTube Trending Top 50 ───────────────────────────────────────

def _fetch_youtube_trending() -> dict[str, list[tuple[str, float]]]:
    """
    Fetches the top 50 currently trending YouTube videos (mostPopular chart).
    Uses YOUTUBE_API_KEY — 1 quota unit, very cheap.

    Scoring: rank 1 = 100 pts down to rank 50 ≈ 8 pts (linear).
    Topics mapped to categories via _CATEGORY_KEYWORDS.
    Returns {category: [(topic_phrase, score), ...]}
    """
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        return {}

    results: dict[str, list[tuple[str, float]]] = {cat: [] for cat in CATEGORIES}
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "key":        api_key,
                "chart":      "mostPopular",
                "regionCode": "US",
                "maxResults": 50,
                "part":       "snippet",
            },
            timeout=12,
        )
        if not r.ok:
            log.debug("YouTube trending: HTTP %d", r.status_code)
            return {}

        items = r.json().get("items", [])
        for pos, item in enumerate(items):
            snippet = item.get("snippet", {})
            title   = snippet.get("title", "").strip().lower()
            desc    = snippet.get("description", "")[:200].lower()
            text    = f"{title} {desc}"

            # rank 1 = 100, rank 50 ≈ 8, linear decay
            score = max(8.0, 100.0 * (1.0 - pos / max(len(items) - 1, 1)))

            for cat, keywords in _CATEGORY_KEYWORDS.items():
                if any(kw in text for kw in keywords):
                    # Use title as seed — it's already a proved viral phrase
                    results[cat].append((title, score))
                    break

        mapped = sum(len(v) for v in results.values())
        log.info("YouTube Trending top-%d: %d videos mapped to categories",
                 len(items), mapped)
    except Exception as exc:
        log.debug("YouTube trending fetch: %s", exc)

    return results


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_comment_boost() -> dict[str, int]:
    try:
        p = Path(__file__).parent.parent / "logs" / "auto_fixes.json"
        if p.exists():
            return json.loads(p.read_text()).get("category_boost", {})
    except Exception:
        pass
    return {}


def _recent_category_counts(logs_dir: Path, n: int = 30) -> dict[str, int]:
    """Count how many times each category appears in the last n uploaded videos."""
    try:
        path = logs_dir / "video_results.json"
        if not path.exists():
            return {}
        results = json.loads(path.read_text())
        counts: dict[str, int] = {}
        for r in results[-n:]:
            cat = r.get("intent", "")
            if cat:
                counts[cat] = counts.get(cat, 0) + 1
        return counts
    except Exception:
        return {}


def _prioritise_categories(
    cats: list[str],
    used_today: set[str],
    weights: dict[str, float],
    logs_dir: Path | None = None,
    trending_seeds: dict | None = None,
) -> list[str]:
    available = [c for c in cats if c not in used_today]
    if not available:
        available = list(cats)

    boost         = _load_comment_boost()
    recent_counts = _recent_category_counts(logs_dir, n=30) if logs_dir else {}

    # Trending bonus: categories with active Google Trends hits get a +0 to +65
    # score boost so they rise above frequency-penalised categories.
    # Raw trend scores are 95-185 (95 base + 45/extra market); normalise to 0-65.
    trend_bonus: dict[str, float] = {}
    if trending_seeds:
        for cat, seeds in trending_seeds.items():
            if seeds:
                top = max(s for _, s in seeds[:3])      # best of top 3
                trend_bonus[cat] = min((top - 95) / 2, 65)  # normalised 0-65

    def _score(c: str) -> float:
        perf     = weights.get(c, 50.0)                      # 0-100 retention %
        cb       = boost.get(c, 0) * 5                       # viewer request boost
        freq_pen = min(recent_counts.get(c, 0), 5) * 11      # 0-55 penalty
        freq_bon = 30 if recent_counts.get(c, 0) == 0 else 0 # never-used bonus
        trend    = trend_bonus.get(c, 0)                     # 0-65 trending bonus
        return perf + cb - freq_pen + freq_bon + trend

    # Shuffle BEFORE sorting so equal-score categories get random order rather
    # than always putting SPACE first (SPACE is first in the CATEGORIES list).
    random.shuffle(available)
    available.sort(key=_score, reverse=True)
    return available


def _fetch_trending_hints() -> dict[str, str]:
    """Use Groq to fetch one AI-generated trending angle hint per category."""
    keys = [os.getenv("GROQ_API_KEY_1", "").strip(), os.getenv("GROQ_API_KEY_2", "").strip(), os.getenv("GROQ_API_KEY_3", "").strip(), os.getenv("GROQ_API_KEY_4", "").strip()]
    for key in keys:
        if not key:
            continue
        try:
            cats_str = ", ".join(CATEGORIES)
            r = quota_post(
                _GROQ_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": _GROQ_MODEL,
                    "messages": [{
                        "role": "system",
                        "content": (
                            "You are a viral content strategist. "
                            "Return ONLY valid JSON, no markdown. "
                            'Format: {"CATEGORY": "hint"} for each category.'
                        ),
                    }, {
                        "role": "user",
                        "content": (
                            f"For each category: {cats_str}\n"
                            "Give ONE trending angle in 8-12 words — fresh, specific, "
                            "currently viral on YouTube in 2025. Focus on recent discoveries, "
                            "counterintuitive facts, or newly revealed historical truths."
                        ),
                    }],
                    "temperature": 0.7,
                    "max_tokens": 400,
                },
                timeout=15,
            )
            if r.ok:
                raw = r.json()["choices"][0]["message"]["content"].strip()
                m   = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    data = json.loads(m.group())
                    if isinstance(data, dict):
                        return data
        except Exception as exc:
            log.debug("Trend hints: %s", exc)
    return {}


def _wikipedia_novelty_score(topic: str) -> int:
    """
    Two-signal novelty score (0-100):
      30% — lexical signal: presence of discovery/novelty keywords in Wikipedia extract
      70% — recency signal: days since last Wikipedia page edit (100=today, 0=90+ days)
    Free, no API key required.
    Returns 50 (neutral) on any error so it never blocks the pipeline.
    """
    try:
        # Recency signal: check last edit date via recentchanges API
        rc = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "recentchanges",
                    "rctitle": topic, "rclimit": "1", "format": "json"},
            timeout=8,
        )
        recency_score = 0
        if rc.ok:
            changes = rc.json().get("query", {}).get("recentchanges", [])
            if changes:
                from datetime import datetime, timezone
                ts = changes[0].get("timestamp", "")
                if ts:
                    edited = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    days_ago = (datetime.now(timezone.utc) - edited).days
                    recency_score = max(0, int(100 - (days_ago / 90) * 100))

        # Lexical signal: check extract for discovery keywords
        ex = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "titles": topic,
                    "prop": "extracts", "exintro": True,
                    "explaintext": True, "format": "json"},
            timeout=8,
        )
        lexical_score = 0
        if ex.ok:
            pages = ex.json().get("query", {}).get("pages", {})
            extract = " ".join(
                p.get("extract", "") for p in pages.values()
            ).lower()
            novelty_words = [
                "discovered", "revealed", "hidden", "secret", "ancient",
                "impossible", "mystery", "unknown", "lost", "forbidden",
                "breakthrough", "first", "new", "recent", "confirmed",
            ]
            hits = sum(1 for w in novelty_words if w in extract)
            lexical_score = min(100, hits * 15)

        score = int(lexical_score * 0.30 + recency_score * 0.70)
        log.debug("Novelty score for '%s': %d (lexical=%d recency=%d)",
                  topic[:40], score, lexical_score, recency_score)
        return score

    except Exception as exc:
        log.debug("Wikipedia novelty check: %s", exc)
        return 50  # neutral fallback


_CURIOSITY_GAP_PATTERNS = [
    # Curiosity gap: implies hidden/forbidden knowledge
    (r"scientists? found|discovered|revealed|hidden|secret|nobody told|"
     r"never taught|forbidden|they don.?t want|suppressed|covered up", 30),
    # Surprise: violates expectation
    (r"impossible|defies|shouldn.?t|can.?t exist|shouldn.?t be possible|"
     r"breaks (the )?rules|shouldn.?t work|against (all )?odds", 25),
    # Contradiction: attacks widely-held belief
    (r"everything.*(wrong|false|lie)|wrong about|myth|actually|"
     r"contrary to|opposite of|turns out|in fact", 20),
    # Mystery: open question
    (r"why|how (is it possible|does|could)|what (really |actually )?happen|"
     r"mystery|no.?one knows|still unknown|unexplained|unsolved", 15),
    # Specificity: exact numbers / real places / real science
    (r"\d[\d,]*(\.\d+)?\s*(km|miles?|ton|year|second|billion|million|"
     r"percent|degree|meter|kg|lb)", 10),
]


def _curiosity_gap_score(title: str) -> int:
    """Heuristic title quality signal, not a viral prediction."""

    lower = title.lower().strip()
    words = re.findall(r"[a-z0-9]+", lower)

    score = 0

    for pattern, pts in _CURIOSITY_GAP_PATTERNS:
        if re.search(pattern, lower):
            score += pts

    score = min(30, score)

    if re.match(r"^(why|how|what|where|when|could|can)\b", lower):
        score += 20

    if "?" in title:
        score += 10

    if re.search(r"\b\d+(?:[.,]\d+)?\b", lower):
        score += 15

    if 5 <= len(words) <= 14:
        score += 15

    if 20 <= len(title) <= 75:
        score += 10

    if re.search(
        r"\b(if|without|inside|beneath|beyond|never)\b",
        lower
    ):
        score += 10

    if re.search(
        r"\b(amazing facts|random facts|shocking facts|"
        r"mind blowing facts|unbelievable facts)\b",
        lower
    ):
        score -= 35

    return max(0, min(100, score))


def _check_saturation(title: str) -> str:
    """
    Returns 'pass', 'penalty', or 'reject' based on view velocity of top 10 results.
    Uses YOUTUBE_API_KEY (research project) — does NOT count against upload quota.
    Falls back to 'pass' when API key is missing.
    """
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        return "unknown"
    try:
        # Step 1: search top 10 results for this title
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": api_key, "q": title,
                "type": "video", "order": "relevance",
                "maxResults": "10", "part": "id",
            },
            timeout=10,
        )
        if not r.ok:
            return "unknown"
        items = r.json().get("items", [])
        if not items:
            return "unknown"

        video_ids = ",".join(i["id"]["videoId"] for i in items if "videoId" in i.get("id", {}))
        if not video_ids:
            return "unknown"

        # Step 2: fetch view counts (videos.list = 1 unit — very cheap)
        s = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"key": api_key, "id": video_ids,
                    "part": "statistics", "maxResults": "10"},
            timeout=10,
        )
        if not s.ok:
            return "unknown"

        view_counts = []
        for item in s.json().get("items", []):
            vc = item.get("statistics", {}).get("viewCount")
            if vc:
                view_counts.append(int(vc))

        if not view_counts:
            return "unknown"

        view_counts.sort()
        median = view_counts[len(view_counts) // 2]

        if median > _SATURATION_MEDIAN_PENALTY:
            log.debug("Saturation: median views=%d — REJECT (>500k)", median)
            return "reject"
        if median > _SATURATION_MEDIAN_PASS:
            log.debug("Saturation: median views=%d — penalty (100k-500k)", median)
            return "penalty"
        log.debug("Saturation: median views=%d — pass (<100k)", median)
        return "pass"

    except Exception as exc:
        log.debug("Saturation check error: %s", exc)
        return "unknown"


def _count_youtube_results(query: str, api_key: str) -> int:
    """Count how many YouTube videos exist for a search query."""
    try:
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "key": api_key, "q": query,
                "type": "video", "part": "id",
                "maxResults": "50",
            },
            timeout=10,
        )
        if r.ok:
            return r.json().get("pageInfo", {}).get("totalResults", 999999)
    except Exception:
        pass
    return 999999


def _find_best_seo_title(
    base_title: str,
    seed: str,
    category: str
) -> tuple[str, int]:
    """Measure competition without rewriting creative titles."""

    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()

    if not api_key:
        return base_title, 999999

    count = _count_youtube_results(base_title, api_key)

    log.info(
        "SEO competition estimate: %s (%d results)",
        base_title[:70], count
    )

    return base_title, count


def _groq_title_from_search(phrase: str, category: str, wiki_summary: str = "") -> tuple[str, str]:
    """
    Take an actual YouTube search phrase a real person typed and turn it into
    a video title that KEEPS the exact keywords so the video ranks for that search.
    This is different from _groq_expand which invents a fresh angle — here we
    honour the search intent and reformat only for CTR.
    """
    keys = [os.getenv("GROQ_API_KEY_1", "").strip()]
    for key in keys:
        if not key:
            continue
        try:
            r = quota_post(
                _GROQ_URL,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": _GROQ_MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Create a natural YouTube search title, 3-10 words, 15-60 characters. "
                                "Preserve the subject and exact question intent. Prefer the original search phrase. "
                                "No emojis, hashtags, numbers, sensational claims or extra angles. "
                                "Use supplied evidence only. If it cannot answer the question, return empty fields. "
                                "Return JSON with title and description (one supported answer sentence)."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Search phrase (what a real viewer typed): \"{phrase}\"\n"
                                f"Category: {category}\n"
                                + (f"Verified facts to use: {wiki_summary[:1800]}\n" if wiki_summary else "")
                                + "Generate a YouTube title. KEEP the core keywords. Make it specific "
                                "and clickable. Use only facts supported by the supplied evidence."
                            ),
                        },
                    ],
                    "temperature": 0.25,
                    "max_tokens":  1200,
                    "reasoning_effort": "low",
                    "response_format": {"type": "json_object"},
                },
                timeout=20,
            )
            if not r.ok:
                log.warning("Groq topic request failed: HTTP %s", r.status_code)
            if r.ok:
                body = r.json()
                choices = body.get("choices") or []

                if not choices:
                    log.warning("GROQ RESPONSE: no choices returned")
                    continue

                choice = choices[0]
                message = choice.get("message") or {}
                content = message.get("content") or ""
                reasoning = message.get("reasoning") or ""
                usage = body.get("usage") or {}

                log.info(
                    "GROQ RESPONSE: finish=%s content_chars=%d reasoning_chars=%d prompt_tokens=%s completion_tokens=%s",
                    choice.get("finish_reason"),
                    len(content),
                    len(reasoning),
                    usage.get("prompt_tokens"),
                    usage.get("completion_tokens")
                )

                raw = content.strip()

                if not raw:
                    log.warning("GROQ RESPONSE: empty final content")
                    continue

                log.info("GROQ TITLE CONTENT: %r", raw[:500])
                m   = re.search(r'\{.*\}', raw, re.DOTALL)
                if m:
                    data  = json.loads(m.group())
                    title = data.get("title", "").strip()
                    desc  = data.get("description", "").strip()
                    if title and len(title) >= 10:
                        log.warning("Search-matched title for '%s': %s", phrase[:40], title[:60])
                        return title, desc
        except Exception as exc:
            log.warning("_groq_title_from_search: %s", exc)
    return "", ""



def _safe_numeric_title(title, seed, evidence):
    """Remove numerical title claims absent from source evidence."""

    pattern = r"\d+(?:[.,]\d+)*(?:[kKmMbB%])?"

    numbers = re.findall(pattern, title)

    source_numbers = set(
        re.findall(pattern, evidence)
    )

    unsupported = [
        n for n in numbers
        if n not in source_numbers
    ]

    if not unsupported:
        return title

    clean = seed.strip().rstrip("?").strip()

    clean = re.sub(
        r"\s+explained$",
        "",
        clean,
        flags=re.IGNORECASE
    )

    if re.search(pattern, clean):
        return ""

    if re.match(
        r"^(what|why|how|where|when|can|could|would)\b",
        clean,
        flags=re.IGNORECASE
    ):
        clean += "?"

    clean = clean[:69]

    log.info(
        "Unsupported numerical title removed: %s",
        unsupported
    )

    return clean[:1].upper() + clean[1:]


def _build_topic(category: str, seed: str, produced: list[dict],
                 trend_hint: str = "", is_search_phrase: bool = False, evidence=None) -> dict | None:
    # Wikipedia verification first — skip topic if no article found
    wiki_summary = evidence if evidence is not None else _wikipedia_verify(seed)
    if not wiki_summary:
        log.info("Wikipedia: no article for '%s' — skipping", seed[:40])
        return None
    log.info("Wikipedia verified seed '%s'", seed[:40])

    # If seed IS a real human search phrase (≥4 words or explicitly flagged),
    # keep its keywords in the title so the video ranks for that exact search.
    # _groq_title_from_search preserves the search phrase keywords.
    # _groq_expand invents a fresh angle — good for seeds, bad for search phrases.
    from seo_v31 import clean_title, local_title
    title = local_title(seed)
    if title:
        # Keep the original search phrase for history; use only evidence for description.
        description = wiki_summary[:500]
        if not clean_title(title, seed):
            title = ''
    if not title:
        title, description = _groq_title_from_search(seed, category, wiki_summary)
        title = clean_title(title, seed) if title else ''

    if not title:
        log.warning("TOPIC REJECT: Groq returned no title for %s", seed[:100])
        return None

    if _is_duplicate(title, produced):
        log.info("Duplicate — skipping: %s", title[:60])
        return None

    saturation = _check_saturation(title)
    if saturation == "reject":
        log.info(
            "High competition: applying ranking penalty to %s",
            title[:60]
        )

    # SEO upgrade — find lowest competition title variant
    competition_count = -1  # approximate totalResults is not a ranking metric

    if _is_duplicate(title, produced):
        log.info("SEO title duplicate rejected: %s", title[:60])
        return None

    # Curiosity gap validation — reject generic titles
    curiosity = _curiosity_gap_score(title)
    if len(title.strip()) < 15 or not description.strip():
        log.info("Incomplete topic rejected: %s", title[:60])
        return None

    if re.fullmatch(
        r"(?:\W)*(?:amazing|random|shocking|interesting|"
        r"unbelievable|mind blowing)\s+facts(?:\W)*",
        title.lower()
    ):
        log.info("Generic title rejected: %s", title[:60])
        return None

    if curiosity < 30:
        log.info(
            "Low curiosity score=%d; applying ranking penalty",
            curiosity
        )

    # Wikipedia novelty score — warn if stale but don't hard-block
    novelty = _wikipedia_novelty_score(category + " " + seed)
    if novelty < 20:
        log.info("Low novelty score (%d) for: %s — proceeding with warning", novelty, title[:60])

    # Sub-topic performance signal (from analytics history)
    performance_score = _subtopic_performance_score(seed, category)

    # Combined viral opportunity score (0-100)
    # Weights: trend 30%, search 20%, novelty 15%, curiosity 15%, performance 10%, saturation 10%
    saturation_bonus = 10 if saturation == "pass" else (5 if saturation == "penalty" else 0)
    trend_score      = min(100, float(trend_hint[:3].strip()) if trend_hint and trend_hint[:3].isdigit() else 50)
    viral_score      = (
        0.30 * trend_score
      + 0.20 * 50             # search score placeholder (autocomplete already used for ranking)
      + 0.15 * novelty
      + 0.15 * curiosity
      + 0.10 * performance_score
      + 0.10 * saturation_bonus * 10
    )
    log.info("Viral score for '%s': %.1f (novelty=%d curiosity=%d perf=%.0f)",
              title[:50], viral_score, novelty, curiosity, performance_score)

    return {
        "title":            title[:200],
        "description":      description[:500],
        "intent":           category,
        "source":           "Visionary Minds",
        "published_at":     datetime.utcnow().isoformat(),
        "article_url":      "",
        "seed":             seed,
        "trend_hint":       trend_hint[:100] if trend_hint else "",
        "novelty_score":    novelty,
        "curiosity_score":  curiosity,
        "saturation":       saturation,
        "viral_score":        round(viral_score, 1),
        "performance_score":  performance_score,
        "wiki_summary":       wiki_summary,
        "competition_count":  competition_count,
    }



from functools import lru_cache


def _evidence_relevant(seed, title, extract, aliases):
    """Conservative subject relevance check."""

    def terms(text):
        words = re.findall(r"[a-zA-Z]+", text.lower())
        return {
            w[:-1] if len(w) > 4 and w.endswith("s") else w
            for w in words
            if len(w) > 2
        }

    stop = set(
        "the and what why how would could should "
        "happen really actually does explained "
        "about facts exist disappear disappeared "
        "big small are was were have has with "
        "from that this will can most very "
        "than for into you your".split()
    )

    title_lower = title.lower()

    blocked = (
        "marvel cinematic universe",
        "fictional character",
        "disambiguation",
        "(film)",
        "(novel)",
        "(video game)",
        "(television series)",
        "one tree hill",
        "(tv series)",
        "(album)",
        "(song)",
        "(manga)",
        "(anime)",
        "(episode)"
    )

    if any(x in title_lower for x in blocked):
        return False

    if title_lower.startswith(("list of ", "avengers")):
        return False

    if re.search(r"\bseason\s+\d+\b", title_lower):
        return False

    if re.search(
        r"\b(television series|teen drama|fictional character|"
        r"television episode|studio album|sitcom)\b",
        extract[:400].lower()
    ):
        return False

    subject = terms(seed) - stop
    title_words = terms(title)
    evidence_words = terms(extract)

    for phrase, canonical in aliases.items():
        if phrase in seed.lower():
            if title_lower == canonical.lower():
                return True

    if not subject:
        return False

    overlap = subject & title_words

    if not overlap:
        return False

    coverage = len(overlap) / len(subject)

    if coverage < 0.5:
        return False

    if not subject & evidence_words:
        return False

    return True


@lru_cache(maxsize=256)
def _wikipedia_verify(seed: str) -> str:
    """Retrieve relevant background evidence without bypassing verification."""

    url = "https://en.wikipedia.org/w/api.php"

    headers = {
        "User-Agent": (
            "VisionaryMindsResearch/3.1 "
            "(https://github.com/iqbal-7564/Youtube-Automation)"
        ),
        "Accept": "application/json"
    }

    aliases = {

        "cats purr": "Purr",
        "pulsars": "Pulsar",
        "octopuses have three hearts": "Octopus",
        "octopus see": "Octopus",
        "bottom of the ocean": "Deep sea",
        "deepest sea creature": "Deep-sea fish",
        "crows can recognise": "Crow",
        "dolphins call each other": "Dolphin",
        "animal migration": "Animal migration",
        "crispr": "CRISPR gene editing",
        "nuclear fusion": "Nuclear fusion",
        "permafrost": "Permafrost",
        "tidal forces": "Tidal acceleration",
        "sahara was": "African humid period",
        "sun loses": "Sun",
        "mars has the tallest volcano": "Olympus Mons",
        "coral reefs": "Coral reef",
        "trees disappeared": "Tree",
        "trees disappear": "Tree",
        "why do we dream": "Dream",
        "deep is the ocean": "Ocean",
        "sun disappeared": "Sun",
        "sun disappears": "Sun",
        "size of the universe": "Observable universe",
        "big is the universe": "Observable universe",
        "black hole": "Black hole",
        "ocean pressure": "Hydrostatic pressure",
        "northern lights": "Aurora",
        "solar wind": "Solar wind",
        "octopus": "Octopus",
        "octopuses": "Octopus",
        "tardigrades": "Tardigrade",
        "mantis shrimp": "Mantis shrimp",
        "coral reefs": "Coral reef",
        "dna stores data": "DNA digital data storage",
        "antibiotics": "Antimicrobial resistance",
        "mariana trench": "Mariana Trench",
        "black holes": "Black hole",
        "neutron stars": "Neutron star",
        "immortal jellyfish": "Turritopsis dohrnii",
        "bioluminescent": "Bioluminescence",
        "lightning": "Lightning",
        "underwater waterfalls": "Denmark Strait overflow",
        "ocean currents": "Ocean current",
        "volcanoes": "Volcano",
        "elephants": "Elephant"
    }

    stop = set(
        "the a an of in on at is are was were and or to for "
        "with by from that how why what really actually does "
        "do can could would happen explained have has than "
        "most ever very".split()
    )

    words = re.findall(r"[a-zA-Z][a-zA-Z-]+", seed.lower())
    keywords = [w for w in words if w not in stop]


    # Retrieve known subject articles directly before broad search.
    matched = [
        (phrase, title)
        for phrase, title in aliases.items()
        if phrase in seed.lower()
    ]

    matched.sort(key=lambda item: -len(item[0]))

    for phrase, title in matched[:2]:
        try:
            response = requests.get(
                url,
                headers=headers,
                params={
                    "action": "query",
                    "titles": title,
                    "prop": "extracts|pageprops",
                    "explaintext": 1,
                    "redirects": 1,
                    "format": "json",
                    "formatversion": 2
                },
                timeout=8
            )

            if response.status_code in (403, 429):
                return ""

            if not response.ok:
                continue

            for page in response.json().get("query", {}).get("pages", []):
                if "missing" in page:
                    continue

                if "disambiguation" in page.get("pageprops", {}):
                    continue

                actual_title = page.get("title", "")
                extract = page.get("extract", "")

                if actual_title.casefold() != title.casefold():
                    continue

                if not _evidence_relevant(
                    seed, actual_title, extract, aliases
                ):
                    continue

                evidence = _select_evidence(seed, extract)

                if evidence:
                    log.info(
                        "Direct evidence accepted: %s (%d chars)",
                        actual_title, len(evidence)
                    )
                    return evidence

        except Exception as exc:
            log.warning(
                "Direct evidence retrieval failed: %s",
                type(exc).__name__
            )

    queries = [
        title for phrase, title in aliases.items()
        if phrase in seed.lower()
    ]

    queries.extend([
        seed,
        " ".join(keywords[:5]),
        " ".join(keywords[:3])
    ])

    queries = list(dict.fromkeys(q for q in queries if q))

    for query in queries[:4]:
        try:
            r = requests.get(
                url,
                headers=headers,
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrlimit": 3,
                    "gsrnamespace": 0,
                    "prop": "extracts|pageprops",

                    "explaintext": 1,
                    "exlimit": 3,
                    "redirects": 1,
                    "format": "json",
                    "formatversion": 2
                },
                timeout=8
            )

            if not r.ok:
                log.warning(
                    "Wikipedia HTTP %s for '%s'",
                    r.status_code, query[:70]
                )
                if r.status_code in (403, 429):
                    break
                continue

            data = r.json()

            if "error" in data:
                log.warning(
                    "Wikipedia API error: %s",
                    data["error"].get("code", "unknown")
                )
                continue

            pages = data.get("query", {}).get("pages", [])

            for page in sorted(
                pages, key=lambda x: x.get("index", 999)
            ):
                if "disambiguation" in page.get("pageprops", {}):
                    continue

                extract = page.get("extract", "").strip()
                title = page.get("title", "")

                if len(extract) < 80:
                    continue

                evidence_words = set(re.findall(
                    r"[a-zA-Z]+",
                    (title + " " + extract).lower()
                ))

                if not _evidence_relevant(
                    seed, title, extract, aliases
                ):
                    log.info(
                        "Wikipedia irrelevant article rejected: %s",
                        title[:100]
                    )
                    continue

                log.info(
                    "Wikipedia evidence found: '%s' -> '%s'",
                    seed[:60], title
                )

                evidence = _select_evidence(seed, extract)

                if not evidence:
                    log.info("Insufficient relevant evidence: %s", title)
                    continue

                log.info(
                    "Evidence selected: %d characters",
                    len(evidence)
                )
                return evidence

        except Exception as exc:
            log.warning(
                "Wikipedia request failed: %s",
                type(exc).__name__
            )

    log.info("Wikipedia evidence unavailable: %s", seed[:70])
    return ""


def _groq_expand(category: str, seed: str, trend_hint: str = "") -> tuple[str, str]:
    keys = [os.getenv("GROQ_API_KEY_1", "").strip(), os.getenv("GROQ_API_KEY_2", "").strip(), os.getenv("GROQ_API_KEY_3", "").strip(), os.getenv("GROQ_API_KEY_4", "").strip()]
    for key in keys:
        if not key:
            continue
        try:
            r = quota_post(
                _GROQ_URL,
                headers={"Authorization": f"Bearer {key}",
                         "Content-Type": "application/json"},
                json={
                    "model": _GROQ_MODEL,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You generate specific, mind-blowing world-fact video topics. "
                                "IMPORTANT: Only generate topics based on real, verifiable facts. "
                                "Never invent statistics, events, or claims. "
                                "Return ONLY valid JSON with no markdown: "
                                "{\"title\": \"...\", \"description\": \"...\"} "
                                "Title: max 80 chars. Use curiosity-gap psychology — imply "
                                "hidden or forbidden knowledge. "
                                "Good: 'The Impossible Thing Scientists Found in Deep Ocean' "
                                "Bad:  'Amazing Ocean Facts' "
                                "Description: 1-2 sentences with the most surprising specific detail. "
                                "Focus on FRESH ANGLES: recent discoveries, counterintuitive facts, "
                                "or surprising connections to modern life. Make it feel like "
                                "something people would share right now."
                            ),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Category: {category}\n"
                                f"Seed topic: {seed}\n"
                                + (f"Trending angle hint: {trend_hint}\n" if trend_hint else "") +
                                "Generate a fresh, surprising angle on this topic for a viral "
                                "YouTube Shorts video. Prioritize recent discoveries or "
                                "counterintuitive facts. Use the trending hint if provided."
                            ),
                        },
                    ],
                    "temperature": 0.90,
                    "max_tokens":  200,
                },
                timeout=20,
            )
            if not r.ok:
                log.warning("Groq topic request failed: HTTP %s", r.status_code)
            if r.ok:
                raw = r.json()["choices"][0]["message"]["content"].strip()
                m   = re.search(r'\{.*\}', raw, re.DOTALL)
                if m:
                    data = json.loads(m.group())
                    if data.get("title"):
                        return data["title"], data.get("description", "")
        except Exception as exc:
            log.warning("Groq topic expand: %s", exc)
    return "", ""


def _is_duplicate(title: str, produced: list[dict]) -> bool:
    return any(_sim(title.lower(), p.get("title", "").lower()) > 0.80
               for p in produced)


def _load_produced_today(logs_dir: Path) -> list[dict]:
    try:
        path  = logs_dir / "video_results.json"
        if not path.exists():
            return []
        today = datetime.utcnow().date().isoformat()
        return [r for r in json.loads(path.read_text())
                if r.get("uploaded_at", "").startswith(today)]
    except Exception:
        return []


def _load_full_history(logs_dir: Path) -> list[dict]:
    try:
        path = logs_dir / "video_results.json"
        if not path.exists():
            return []
        return json.loads(path.read_text())
    except Exception:
        return []


def _load_performance_weights(logs_dir: Path) -> dict[str, float]:
    try:
        path = logs_dir / "performance_history.json"
        if not path.exists():
            return {}
        data = json.loads(path.read_text())
        # Support both flat {cat: pct} and nested {cat: {avg_retention_pct: pct}}
        weights = {}
        for cat, info in data.items():
            if isinstance(info, dict):
                weights[cat] = info.get("avg_retention_pct", 50.0)
            elif isinstance(info, (int, float)):
                weights[cat] = float(info)
        return weights
    except Exception:
        return {}


def _subtopic_performance_score(seed: str, category: str) -> float:
    """
    Return sub-topic level performance score (0-100) from analytics history.
    Normalizes the seed to a key and looks it up in subtopic_history.json.
    Falls back to category average, then 50 (neutral) if no data.
    """
    try:
        logs_dir = Path(__file__).parent.parent / "logs"
        path     = logs_dir / "subtopic_history.json"
        if path.exists():
            data = json.loads(path.read_text())
            # Normalize seed to a simple key
            key = re.sub(r"[^a-z0-9]", "_", seed.lower().strip())[:40]
            if key in data:
                return float(data[key].get("avg_retention_pct", 50.0))
            # Try partial match
            for k, v in data.items():
                if k in key or key in k:
                    return float(v.get("avg_retention_pct", 50.0))
        # Fall back to category average
        perf_path = logs_dir / "performance_history.json"
        if perf_path.exists():
            perf = json.loads(perf_path.read_text())
            cat_data = perf.get(category, {})
            if isinstance(cat_data, dict):
                return float(cat_data.get("avg_retention_pct", 50.0))
            elif isinstance(cat_data, (int, float)):
                return float(cat_data)
    except Exception:
        pass
    return 50.0
