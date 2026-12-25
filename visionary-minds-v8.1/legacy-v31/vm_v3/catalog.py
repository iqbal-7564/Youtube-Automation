"""Curated facts and explicit visual contracts. All visual inputs are local."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Scene:
    visual: str
    title: str
    phrases: tuple[str,...]
    note: str
    spec: list | None = None
@dataclass(frozen=True)
class Lesson:
    title: str
    category: str
    sources: tuple[str,...]
    scenes: tuple[Scene,...]

CATALOG={
"quantum-tunneling":Lesson(
    "How electrons tunnel through barriers", "Physics",
    ("https://openstax.org/books/university-physics-volume-3/pages/7-6-the-quantum-tunneling-of-particles-through-potential-barriers",
     "https://volga.eng.yale.edu/teaching-resources/flash-drives/methods-and-materials",
     "https://www-inst.eecs.berkeley.edu/~ee16a/sp20/mt2_ans.pdf#page=14"),
    (
    Scene("chip","The impossible crossing",("Inside your electronics,","particles can cross barriers they cannot climb."),"Procedural 3D microchip • artistic scale"),
    Scene("classical","Classical physics",("Without enough energy,","a classical particle bounces back."),"Energy barrier • simplified"),
    Scene("wave","The quantum difference",("An electron's wavefunction fades inside a barrier,","but can extend beyond it."),"Wavefunction • illustrative, not to scale"),
    Scene("width","Thickness changes everything",("Make the barrier thinner,","and tunneling becomes much more likely."),"Same electron energy • qualitative comparison"),
    Scene("memory","Quantum memory",("Flash memory uses controlled tunneling to store charge.","Quantum physics is in your pocket."),"Floating-gate memory • simplified cross-section"),
    )),
"solar-eclipse":Lesson(
    "Why a solar eclipse happens","Space",
    ("https://science.nasa.gov/eclipses/geometry/",),
    (
    Scene("solar","The Sun goes dark",("A solar eclipse happens","when the Moon blocks sunlight."),"Procedural solar view • schematic"),
    Scene("alignment","Perfect alignment",("The Moon moves between the Sun and Earth,","casting a shadow onto our planet."),"Distances and sizes not to scale"),
    Scene("shadow","Two kinds of shadow",("Inside the central shadow, the Sun is completely hidden.","Around it, only part is blocked."),"Umbra and penumbra • not to scale"),
    Scene("solar","A rare alignment",("Only when their paths line up","can a new Moon create a solar eclipse."),"Illustrative eclipse view"),
    )),
"volcano":Lesson(
    "How magma becomes lava","Earth science",
    ("https://www.usgs.gov/faqs/how-do-volcanoes-erupt",),
    (
    Scene("volcano","Beneath the surface",("Deep inside Earth,","rock can melt into magma."),"Procedural volcano cross-section"),
    Scene("chamber","Magma rises",("Less dense magma rises","and can gather in underground chambers."),"Simplified chamber and conduit"),
    Scene("eruption","Breakthrough",("Magma can push through vents","and erupt at the surface."),"Illustrative eruption • not to scale"),
    Scene("lava","From magma to lava",("Once molten rock reaches the surface,","we call it lava."),"Surface lava flow • schematic"),
    )),
}
def get_lesson(slug):
    if slug not in CATALOG:
        raise ValueError(f"Unsupported lesson {slug!r}. Supported: {', '.join(CATALOG)}")
    return CATALOG[slug]
