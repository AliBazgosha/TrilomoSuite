import unittest, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import lumoguard as LG
import auto
import cut
import websearch as WS
import refprofile as RP


def prompt_for(on_camera, **extra):
    seen = {}
    w = WS.Web.__new__(WS.Web)
    w.cfg = {"narrator_on_camera": on_camera}
    w._q = lambda opts: ["m"]
    w.gemini = lambda parts, **kw: seen.setdefault("p", parts[0]["text"]) and {}
    w.storyboard("LUMO: hi\nNARRATOR: hello there.", "style", {"format": "short", **extra})
    return seen["p"]


class OnCameraTest(unittest.TestCase):
    def tearDown(self):
        LG.set_on_camera(False)
        auto.X.pop("cfg", None)
        cut.X.pop("cfg", None)

    def test_scrub_keeps_the_narrator_name_when_he_is_on_camera(self):
        LG.set_on_camera(True)
        self.assertEqual(LG.scrub("LUMO: I am here"), "LUMO: I am here")
        LG.set_on_camera(False)
        self.assertNotIn("LUMO", LG.scrub("LUMO: I am here"))

    def test_a_lumo_line_is_no_longer_skipped_on_camera(self):
        shot = {"line": "LUMO: hello", "speaker": "lumo"}
        LG.set_on_camera(True)
        self.assertFalse(LG.skip_shot(shot))
        auto.X["cfg"] = lambda: {"narrator_on_camera": True}
        self.assertFalse(auto._lumo_shot(shot))
        cut.X["cfg"] = lambda: {"narrator_on_camera": True}
        self.assertTrue(cut.on_camera())
        LG.set_on_camera(False)
        self.assertTrue(LG.skip_shot(shot))
        auto.X["cfg"] = lambda: {"narrator_on_camera": False}
        self.assertTrue(auto._lumo_shot(shot))
        cut.X["cfg"] = lambda: {"narrator_on_camera": False}
        self.assertFalse(cut.on_camera())

    def test_safe_prompts_keeps_lumo_items_on_camera(self):
        items = [{"image_prompt": "a", "lumo": True}, {"image_prompt": "b"}]
        LG.set_on_camera(True)
        self.assertEqual(len(LG.safe_prompts(items)), 2)
        LG.set_on_camera(False)
        self.assertEqual(len(LG.safe_prompts(items)), 1)

    def test_storyboard_prompt_puts_the_narrator_in_the_picture(self):
        on = prompt_for(True)
        self.assertIn("NARRATOR ON CAMERA", on)
        self.assertNotIn("LUMO RULE (hard", on)
        self.assertIn('Lumo is the lead actor', on)
        self.assertNotIn("Never include Lumo in the cast", on)
        self.assertIn('"lead"', on)
        off = prompt_for(False)
        self.assertIn("LUMO RULE (hard", off)
        self.assertNotIn("NARRATOR ON CAMERA", off)
        self.assertIn("Never include Lumo in the cast", off)
        self.assertEqual(LG.ON_CAMERA, False)   # the last call set the guard back to the old overlay mode

    def test_one_fixed_look_is_handed_to_every_storyboard(self):
        look = "Lumo: short round body, teal hoodie, no logo"
        on = prompt_for(True, lumo_look=look)
        self.assertIn("LUMO LOOK (fixed", on)
        self.assertIn(look, on)
        self.assertIn("never redesign him", on)
        self.assertIn("Lumo IS the protagonist", on)          # the style guide's old "never the mascot" line is voided
        self.assertNotIn("LUMO LOOK (fixed", prompt_for(False, lumo_look=look))   # the overlay pipeline is untouched

    def test_camera_language_matches_the_reference_channels(self):
        p = prompt_for(True)
        for move in ("slow push-in", "snap punch-in", "parallax"):
            self.assertIn(move, p)
        self.assertNotIn("no lens zooms", p)                  # a small physical move is allowed now
        self.assertIn("no whip pans", p)                      # trailer moves still are not

    def test_narrator_screen_time_is_a_setting(self):
        p = prompt_for(True, narrator_presence=40)
        self.assertIn("NARRATOR SCREEN TIME (hard)", p)
        self.assertIn("about 40% of the shots", p)
        self.assertNotIn("NARRATOR SCREEN TIME", prompt_for(False, narrator_presence=40))

    def test_cut_profile_reaches_the_edit(self):
        cut.X["cfg"] = lambda: {"cut_profile": "mack"}
        self.assertEqual(cut.cut_profile(), "mack")
        cut.X["cfg"] = lambda: {"cut_profile": "pinicore"}
        self.assertEqual(cut.cut_profile(), "pinicore")
        cut.X.pop("cfg", None)
        self.assertEqual(cut.cut_profile(), "pinicore")
        self.assertEqual(RP.split_seconds("pinicore"), 2.0)
        self.assertEqual(RP.split_seconds("mack"), 4.5)

    def test_reference_rhythm_check_matches_the_measured_channels(self):
        ok, warn, text = RP.check("pinicore", 28, 52.4)       # the real Pinicore short
        self.assertTrue(ok, text)
        ok2, warn2, _ = RP.check("pinicore", 16, 52.4)        # our old slow edit: close, still short
        self.assertFalse(ok2)
        self.assertTrue(warn2)
        ok3, _, _ = RP.check("mack", 9, 67.6)                 # the real Mack Space short
        self.assertTrue(ok3)
        self.assertFalse(RP.check("pinicore", 0, 0)[0])


if __name__ == "__main__":
    unittest.main()
