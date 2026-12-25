import tempfile,unittest,json
from pathlib import Path
from PIL import Image
from studio.v5.spec import from_script,validate
from studio.v5.catalog import select_assets
from studio.v5.visuals import frame,animate
from studio.core import probe

def plan(text,title="Engineering"):
    return from_script(title,"documentary","square",text,"adaptive")

class TestAdaptive(unittest.TestCase):
    def test_routing_order_independent(self):
        a=["A scientist checks the lens.","First open it, then insert the part.","Wide versus narrow.","Results: Alpha=2, Beta=8.","In 1990 the first model; in 2000 the second model.","Remember: safety first."]
        self.assertEqual([s["route"] for s in plan("\n".join(a))["shots"]],["photo","diagram","comparison","chart","timeline","text"])
        self.assertEqual([s["route"] for s in plan("\n".join(reversed(a)))["shots"]],["text","timeline","chart","comparison","diagram","photo"])
    def test_no_fabricated_numbers(self):
        p=plan("Revenue grew over the years.\nResults: Alpha=2, Beta=8.")
        self.assertEqual(p["shots"][0]["route"],"photo")
        self.assertEqual(p["shots"][1]["values"],[2,8])
        self.assertEqual(p["shots"][1]["labels"],["Alpha","Beta"])
        natural=plan("Alpha recorded 12 percent, Beta recorded 20 percent.")["shots"][0]
        self.assertEqual(natural["values"],[12,20])
        self.assertEqual(natural["title"],"Measured values (%)")
    def test_strict_validation(self):
        p=plan("Red versus Blue.")
        p["shots"][0]["labels"]=["Red"]
        with self.assertRaisesRegex(ValueError,"exactly two"):validate(p)
    def test_catalog(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);f=d/"lens.png";Image.new("RGB",(32,32),"white").save(f)
            c=d/"catalog.json";c.write_text(json.dumps([dict(path=f.name,type="image",tags=["glass lens","camera"],rights="Original operator-created fixture")]))
            p=select_assets(plan("A glass lens captures light.\nA bird flies over the forest.\nFirst open it, then install it."),c)
            self.assertEqual([s["route"] for s in p["shots"]],["asset_image","photo","diagram"])
            self.assertEqual(p["shots"][0]["asset"],str(f))
            c.write_text(json.dumps([dict(path=f.name,type="image",tags=["glass lens"],rights="")]))
            with self.assertRaises(ValueError):select_assets(plan("A glass lens captures light."),c)
    def test_graphics_all_aspects_and_routes(self):
        p=plan("First open it, then insert the part.\nWide versus narrow.\nResults: A=0, B=8.\nIn 1990 the first model; in 2000 the second model.\nRemember: safety first.")
        for s in p["shots"]:
            for w,h in [(540,540),(540,960),(960,540)]:
                self.assertEqual(frame(p,s,w,h,1).size,(w,h))
                self.assertNotEqual(frame(p,s,w,h,0).tobytes(),frame(p,s,w,h,1).tobytes())
    def test_camera_topic_schematics(self):
        p=plan("First light enters the lens, then reaches the image sensor.\nA wide aperture admits more light, whereas a narrow aperture admits less.","How a camera captures light")
        for s in p["shots"]:
            for w,h in [(540,540),(540,960),(960,540)]:
                self.assertNotEqual(frame(p,s,w,h,0).tobytes(),frame(p,s,w,h,1).tobytes())
    def test_conversion_schematic(self):
        p=plan("Inside the camera, the electronic sensor converts light into an electrical signal.","How a camera captures light")
        s=p["shots"][0]
        self.assertEqual(s["route"],"diagram");self.assertEqual(s["labels"],["light","an electrical signal"])
        for w,h in [(540,540),(540,960),(960,540)]:
            self.assertNotEqual(frame(p,s,w,h,0).tobytes(),frame(p,s,w,h,1).tobytes())
    def test_dpm_config(self):
        from studio.v5.config import load
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/"config.json"
            f.write_text(json.dumps({"sd15":{"scheduler":"dpm","steps":10,"guidance":7.0}}))
            self.assertEqual(load(f)["sd15"]["scheduler"],"dpm")
            f.write_text(json.dumps({"sd15":{"scheduler":"dpm","steps":4,"guidance":1.0}}))
            with self.assertRaises(ValueError):load(f)
    def test_exact_motion_encode(self):
        p=plan("First open it, then insert the part.")
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);animate(p,p["shots"][0],d/"final.png",d/"clip.mp4",540,540,42)
            q=probe(d/"clip.mp4")
            self.assertAlmostEqual(float(q["format"]["duration"]),42/30,places=2)
            self.assertEqual(q["streams"][0]["r_frame_rate"],"30/1")
if __name__=="__main__":unittest.main()
