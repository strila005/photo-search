"""Quick checks without models or real photos: python -m unittest discover tests"""

import os, re, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
os.environ["PHOTO_SEARCH_DATA"] = TMP
sys.path.insert(0, ROOT + "/app")
import common, i18n, words


def read(name):
    with open(f"{ROOT}/app/{name}", encoding="utf-8") as f:
        return f.read()


class Words(unittest.TestCase):
    def match(self, query, text):
        have = set().union(*(words.lemmas(w) for w in words.words(text)))
        return bool(words.query_lemmas(query) & have)

    def test_english(self):
        for q, x in [("dogs", "dog"), ("dog", "dogs"), ("puppy", "dog"), ("child", "children"), ("running", "run"), ("smile", "smiling"),
                     ("boxes", "box"), ("beaches", "beach"), ("berry", "berries"), ("women", "woman"), ("carry", "carried"), ("glass", "glasses")]:  # fmt: skip
            self.assertTrue(self.match(q, x), (q, x))
        for q, x in [("new", "news"), ("car", "cat"), ("mean", "man"), ("king", "kitten")]:
            self.assertFalse(self.match(q, x), (q, x))

    def test_ukrainian(self):
        for q, x in [("собаки", "собака"), ("снігу", "сніг"), ("пес", "собаку"), ("діти", "дитина")]:
            self.assertTrue(self.match(q, x), (q, x))


class Texts(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        f = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
        en, uk = i18n.STRINGS["en"], i18n.STRINGS["uk"]
        self.assertEqual(en.keys(), uk.keys())
        for k in en:
            self.assertEqual(f(en[k]), f(uk[k]), k)

    def test_page_and_script_use_known_texts(self):
        keys = i18n.STRINGS["en"]
        page = read("page.html")
        for k in re.findall(r"\{\{(\w+)\}\}", page):
            self.assertTrue(k in keys or k in ("token", "lang"), k)
        js = read("app.js")
        for k in re.findall(r"\bS\.(\w+)|fmt\('(\w+)'", js):
            self.assertIn("js_" + (k[0] or k[1]), keys)
        for state in ("running", "paused", "index", "done", "error", "stopped"):
            self.assertIn("js_" + state, keys)

    def test_code_uses_known_texts(self):
        for f in os.listdir(ROOT + "/app"):
            if f.endswith(".py"):
                for k in re.findall(r"""\bT\["(\w+)"\]|\bt\("(\w+)\"""", read(f)):
                    self.assertIn(k[0] or k[1], i18n.STRINGS["en"], f)


class Folders(unittest.TestCase):
    def test_add_and_remove(self):
        import add_folder, remove_folder

        os.makedirs(TMP + "/thumbs", exist_ok=True)
        d = os.path.realpath(tempfile.mkdtemp())
        for n in ("a.jpg", "b.PNG", "c.mov", "d.txt", ".hidden.jpg"):
            with open(f"{d}/{n}", "w") as f:
                f.write(n)
        db = common.connect()
        self.assertEqual(common.folders(db), [])
        p = add_folder.plan(db, d)
        self.assertEqual((p["new"], p["video"]), (2, 1))
        self.assertIn("2", add_folder.text(d, p))
        self.assertIsNone(add_folder.refuse(db, d))
        self.assertTrue(add_folder.refuse(db, ROOT + "/app"))
        add_folder.add(db, d)
        self.assertTrue(add_folder.refuse(db, d))
        self.assertEqual(remove_folder.remove(db, d), 0)
        self.assertEqual(common.folders(db), [])
        self.assertTrue(os.path.exists(d + "/a.jpg"))


if __name__ == "__main__":
    unittest.main()
