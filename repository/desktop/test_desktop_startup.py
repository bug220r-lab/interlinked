"""Run a headless C# startup fixture against real child pipes on Windows.

The delayed children cross the desktop's production 30-second startup deadline.
Run from the repository with python -B repository/desktop/test_desktop_startup.py.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


DESKTOP = Path(__file__).resolve().parent
METHODS = (
    "private async Task Start()",
    "private async void OnClosing(object sender, FormClosingEventArgs e)",
    "private void OnServiceExited()",
    "private async void DrainOutput()",
    "private async Task DrainErrors()",
)


def fixture_source(source):
    """Require one complete class-level definition for each tested production method."""
    lines = source.splitlines()
    methods = []
    for signature in METHODS:
        header = "        " + signature
        if lines.count(header) != 1:
            raise ValueError(f"Expected one desktop method with signature {signature}")
        start = lines.index(header)
        if lines[start + 1:start + 2] != ["        {"]:
            raise ValueError(f"Missing opening brace for {signature}")
        for end in range(start + 2, len(lines)):
            if lines[end] == "        }":
                methods.append("\n".join(lines[start:end + 1]))
                break
            if lines[end].strip() and not lines[end].startswith("         "):
                raise ValueError(f"Unexpected class member inside {signature}")
        else:
            raise ValueError(f"Missing closing brace for {signature}")
    imports = "\n".join(line for line in lines if line.startswith("using System"))
    return imports + "\npartial class MainWindow\n{\n" + "\n".join(methods) + "\n}\n"


@unittest.skipUnless(os.name == "nt", "requires the Windows .NET Framework C# compiler")
class DesktopStartupTests(unittest.TestCase):
    def test_startup_and_close_across_service_deadline(self):
        compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        source = (DESKTOP / "Interlinked.cs").read_text(encoding="utf-8-sig")
        with tempfile.TemporaryDirectory(prefix="interlinked-startup-") as temporary:
            directory = Path(temporary)
            methods = directory / "StartupMethods.cs"
            methods.write_text(fixture_source(source), encoding="utf-8-sig")
            exe = directory / "Fixture.exe"
            subprocess.run([
                str(compiler), "/nologo", "/target:exe", "/platform:x64", "/optimize+",
                "/nowarn:0414,0649", "/reference:System.Net.Http.dll",
                "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll",
                "/reference:System.Windows.Forms.dll", "/out:" + str(exe),
                str(methods), str(DESKTOP / "DesktopStartupFixture.cs"),
            ], check=True, timeout=30)
            result = subprocess.run([str(exe), temporary], timeout=90, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertCountEqual(result.stdout.splitlines(), [
                "PASS fast", "PASS late", "PASS idle-close", "PASS busy-close",
                "PASS background-close", "PASS eof-close",
            ])


if __name__ == "__main__":
    unittest.main()
