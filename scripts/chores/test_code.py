"""Exercise bs code on real files, edits, nested checkouts and CLI processes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

if not __package__:  # See _discover.py for discovery without -t scripts.
    __import__("_discover").adopt(globals())

from . import bs_code

BIN = Path(__file__).resolve().parent / "bin"
ROOT = BIN.parents[2]


class CodeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        home = self.root / ".home"
        self.enterContext(patch.dict(os.environ, HOME=str(home), USERPROFILE=str(home)))
        self.index = home / ".cache/bs-chores/code-index/symbols.sqlite3"

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    def code(self, action, target, **kwargs):
        result = bs_code(action, target, root=self.root, **kwargs)
        self.assertTrue(result["ok"], result["summary"])
        self.assertRegex(result["summary"], r"omitted \d+ lines, ~\d+ tokens")
        return result

    def body(self, *args, **kwargs):
        return "\n".join(self.code(*args, **kwargs)["key_lines"])

    def cli(self, *args, wrapper="bs-code"):
        return subprocess.run([sys.executable, "-I", "-B", str(BIN / wrapper), *args], cwd=self.root,
                              capture_output=True, encoding="utf-8", errors="replace")

    def test_window_and_whole_file(self):
        path = self.write("two words.txt", "one\r\nfour\r\nthree\r\n")
        result = self.code("read", path, lines="2:2")
        self.assertEqual(result["key_lines"], ["four"])
        self.assertEqual(result["counts"], {"omitted_lines": 2, "omitted_tokens": 3})
        self.assertIn("lines 2-2 of 3", result["summary"])
        self.assertIn("(1-1, 3-3)", result["summary"])
        path.write_bytes(b"one\n\n\xff")
        result = self.code("read", path, lines="1:3")
        self.assertEqual(result["key_lines"], ["one", "", "\ufffd"])
        self.assertEqual(result["counts"], {"omitted_lines": 0, "omitted_tokens": 0})
        self.assertEqual(self.code("read", path, lines="1:2")["key_lines"], ["one", ""])
        self.assertIn("(2-3)", self.code("read", path, lines="1:1")["summary"])

    def test_python_ranges_docs_unicode_and_ambiguity(self):
        method = '''    # doc
    @tag(
        "λ")
    async def go(self, x: dict[str, int] = {"a": 3}):
        """Résumé."""
        def inside():
            return "λ"
        return inside()'''
        path = self.write("a.py", f"class A:\n{method}\n\nclass B:\n    def go(self): pass\n")
        self.assertEqual(self.body("read", path, symbol="A.go"), method)
        self.assertEqual(self.body("sig", "A.go"), "\n".join(method.splitlines()[:5]))
        self.assertEqual(self.body("read", path, symbol="A.go.inside"),
                         '        def inside():\n            return "λ"')
        outline = self.body("outline", path)
        self.assertIn("1-9 class A", outline)
        self.assertIn("2-9 def A.go | async def go", outline)
        self.assertIn("7-8 def A.go.inside", outline)
        self.assertNotIn("return", outline)
        for action in ("read", "sig", "callers"):
            result = bs_code(action, path if action == "read" else "go", root=self.root, symbol="go")
            self.assertFalse(result["ok"])
            self.assertRegex(result["summary"], r"ambiguous.*A\.go.*B\.go")

    def test_rust_items_and_nested_spans(self):
        method = '''    /// Run it.
    #[cfg(any(
        test, feature = "}"
    ))]
    pub async fn run(&self, a: [u8; 2]) -> Result<(), E> {
        let string = r##" } /* fn ghost() { "##;
        /* } /* nested */ } */
        fn local() { let ch = '}'; }
        Ok(())
    }'''
        path = self.write("items.rs", '''pub mod app {
pub struct Job<'a>(&'a str);
enum State { Busy, Done }
trait Work { fn run(&self); }
const MSG: &str = ";";
macro_rules! emit { ($v:expr) => { println!("{}", $v) }; }
impl<'a> Work for Job<'a> {
''' + method + "\n}\n}\nmod other;\n")
        outline = self.body("outline", path)
        for item in ("mod app", "struct app::Job", "enum app::State", "trait app::Work",
                     "fn app::Work::run", "macro_rules app::emit", "impl app::Job",
                     "const app::MSG", "mod other"):
            self.assertIn(item, outline)
        self.assertNotIn("ghost", outline)
        self.assertNotIn("Ok(())", outline)
        self.assertEqual(self.body("read", path, symbol="Job::run"), method)
        self.assertEqual(self.body("read", path, symbol="impl Job"), "impl<'a> Work for Job<'a> {\n" + method + "\n}")
        self.assertEqual(self.body("read", path, symbol="Work::run"), "fn run(&self);")
        self.assertEqual(self.body("read", path, symbol="local"), "        fn local() { let ch = '}'; }")
        self.assertEqual(self.body("sig", "app::Job::run"), method.split(" {\n")[0])
        self.assertEqual(self.body("sig", "MSG"), "const MSG: &str")
        self.assertEqual(self.body("read", path, symbol="MSG"), 'const MSG: &str = ";";')

    def test_shell_forms_heredoc_subshell_and_case(self):
        outer = '''# deploy
deploy () {
    # } ignored
    echo "${var:-}}" '}'
    cat <<'END'
}
pretend() { false; }
END
    function helper {
        echo ok
    }
}'''
        sub = '''build() (
    case "$1" in
        a) echo x;;
    esac
)'''
        self.write("tool", "#!/usr/bin/env bash\n" + outer + "\n" + sub + "\nfunction check()\n{ :; }\n")
        self.assertEqual(self.body("read", "tool", symbol="deploy"), outer)
        self.assertEqual(self.body("read", "tool", symbol="build"), sub)
        self.assertEqual(self.body("sig", "deploy"), "# deploy\ndeploy ()")
        outline = self.body("outline", "tool")
        self.assertIn("function deploy.helper", outline)
        self.assertIn("function check", outline)
        self.assertNotIn("pretend", outline)

    def test_markdown_section_and_fences(self):
        section = "## Start\nwords\n~~~sh\n# ignored\n~~~\n### Nested\nmore"
        self.write("a.md", "Guide\n=====\n" + section + "\n## Next\nbody\n")
        outline = self.body("outline", "a.md")
        self.assertIn("1-11 h1 Guide", outline)
        self.assertIn("3-9 h2 Start", outline)
        self.assertIn("8-9 h3 Nested", outline)
        self.assertNotIn("ignored", outline)
        self.assertEqual(self.body("read", "a.md", symbol="Start"), section)

    def test_find_sort_labels_and_limit(self):
        self.write("a.rs", '// Job\nfn main() { Job::new(); }\nlet s = "Job";\n')
        self.write("z.rs", "pub struct Job;\nimpl Job { fn new() -> Self { Self } }\n")
        result = self.code("find", "Job")
        self.assertEqual([s.split()[1] for s in result["key_lines"]], ["def", "impl", "call", "comment", "comment"])
        self.assertEqual(self.body("find", "Job", kind="def"), "z.rs:1 def pub struct Job;")
        limited = self.code("find", "Job", limit=2)
        self.assertEqual(limited["key_lines"], result["key_lines"][:2])
        self.assertIn("matches from a.rs:2", limited["summary"])
        self.assertEqual(limited["counts"]["omitted_lines"], 3)
        self.assertGreater(limited["counts"]["omitted_tokens"], 0)
        self.assertEqual(self.body("find", "unknown_name"), "")

    def test_callers_qualified_and_comments(self):
        self.write("lib.rs", "impl A { fn go(&self) {} }\nimpl B { fn go(&self) {} }\n")
        self.write("main.rs", 'fn run(a: &A) {\n    a.go();\n    B::go();\n    A::go();\n'
                              '    // A::go()\n    println!("A::go()");\n    A::going();\n}\n')
        self.assertEqual(self.body("callers", "A::go"), "main.rs:2 call a.go();\nmain.rs:4 call A::go();")
        self.write("lib.py", "class Worker:\n    def run(self): pass\n    def do(self): self.run()\n"
                             "Worker().run()\n# run()\nother.run()\n")
        self.assertEqual(self.body("callers", "Worker.run"),
                         "lib.py:3 call def do(self): self.run()\nlib.py:4 call Worker().run()")
        self.write("go.sh", 'emit() { :; }\n# emit\nemit input\nfoo="$(emit)"\necho emit\n')
        self.assertEqual(self.body("callers", "emit"), 'go.sh:3 call emit input\ngo.sh:4 call foo="$(emit)"')

    def test_ignored_forge_checkout_and_offline_search(self):
        for directory in (self.root, self.root / "projects/forge"):
            subprocess.run(["git", "init", "-q", str(directory)], check=True)
        self.write(".gitignore", "/projects/*\n")
        self.write("projects/forge/build.py", "def forge_build(): pass\nforge_build()\n")
        self.write("projects/forge/lib.rs", "fn forge_lib() {}\n")
        self.write("projects/forge/run.sh", "forge_shell() { :; }\n")
        for path in (os.environ["PATH"], str(self.root)):
            with self.subTest(path=path), patch.dict(os.environ, PATH=path):
                self.assertEqual(self.body("sig", "forge_lib"), "fn forge_lib()")
                self.assertEqual(self.body("sig", "forge_shell"), "forge_shell()")
                self.assertIn("build.py:2 call forge_build()", self.body("callers", "forge_build"))

    def test_blob_cache_invalidation_same_size_and_mtime(self):
        path = self.write("edit.py", "def old(): pass\n")
        stamp = path.stat()
        blob = subprocess.check_output(["git", "hash-object", "--no-filters", str(path)], text=True).strip()
        self.assertIn("def old", self.body("outline", path))
        self.assertEqual(self.body("read", path, symbol="old"), "def old(): pass")
        self.write("edit.py", "def new(): pass\n")
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        self.assertIn("def new", self.body("outline", path))
        self.assertFalse(bs_code("read", path, symbol="old")["ok"])
        db = sqlite3.connect(self.index)
        try:
            rows = db.execute("SELECT blob FROM symbols").fetchall()
            self.assertEqual(len(rows), 2)
            self.assertIn((blob,), rows)
        finally:
            db.close()

    def test_concurrent_index_and_language_key(self):
        text = "# heading\ndef work(): pass\n"
        paths = [self.write("a.py", text), self.write("a.md", text)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            outputs = list(pool.map(lambda path: self.body("outline", path), paths * 4))
        for python, markdown in zip(outputs[::2], outputs[1::2], strict=True):
            self.assertIn("def work", python)
            self.assertEqual(markdown, "1-2 h1 heading")
        self.index.rename(self.root / "closed.sqlite3")

    def test_real_build_script_and_rust_file(self):
        script = ROOT / "native/build/test-relocation.sh"
        body = self.body("read", script, symbol="check_pkg_config")
        self.assertIn("def query(module, *options):", body)
        self.assertTrue(body.endswith("PY\n)"))
        self.assertNotIn("check_cmake()", body)
        lock = self.body("read", ROOT / "crates/broadsword/src/lock.rs", symbol="Lock::try_lock")
        self.assertIn("/// Lock an existing file", lock)
        self.assertTrue(lock.endswith("    }"))

    def test_wrappers_and_errors(self):
        self.write("run.py", "def main(): return 1\n")
        result = self.cli("code", "read", "run.py", "--symbol", "main", wrapper="bs")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lines 1-1 of 1", result.stdout)
        self.assertTrue(result.stdout.endswith("def main(): return 1\n"))
        result = self.cli("outline", "run.py", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])
        for args, error in [(("outline", "absent.py"), "absent.py"), (("sig", "xyz"), "unknown symbol"),
                            (("callers", "xyz"), "unknown symbol"),
                            (("read", "run.py", "--symbol", "xyz"), "unknown symbol"),
                            (("read", "run.py", "--lines", "2:1"), "expected --lines")]:
            result = self.cli(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
