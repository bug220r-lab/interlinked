// The public interface accepts publication evidence. All installation paths,
// release digests, ownership checks and the destination are fixed internally.
using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Security.Principal;

public static partial class StartupBinding
{
    const string PriorWorker = "dbbb3f2fa3c6379f9e2d7dbba4c54302bfd8098d400ce59552fc5718f7612ae5";
    const string Worker = "1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd";
    const string PriorDesktopSeal = "e84c9be7628913518a67952d562192e537893f3e9e1167cd33b923b868d0549a";
    const string DesktopSeal = "8bffc60ee101dbddea52f6d9561dcd7b502c70805559646b6777284161814e17";
    const string Backend = "40741fe5d27300de31c9a31cd73d1e31c91e9f47dab1b730267d5e5e89e53984";
    const string SensorExe = "c7225253635605492ea7e091aacdfe701005a0878dd4fedfed6186968efda479";
    const string SensorDll = "c0ad86626b067f4e972546265dca95c9f81ec87e90830ae2cd3c399929a09bd5";

    static string ProgramFiles { get { return Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles); } }
    static string Kit { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), @"Documents\MSI-Project-Library"); } }

    static void CheckToken(bool elevated)
    {
        Need(Environment.Is64BitProcess, "Use 64-bit Windows PowerShell.");
        using (var identity = WindowsIdentity.GetCurrent()) {
            bool admin = new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator);
            Need(elevated == admin, elevated ? "Administrator approval is required." : "Use the enrolled account without elevation.");
        }
    }

    static Spec ProductionSpec()
    {
        string folder = Path.Combine(ProgramFiles, "INTERLINKED Cooler Startup");
        using (var identity = WindowsIdentity.GetCurrent()) {
            Need(identity.User != null && identity.User.AccountDomainSid != null, "An enrolled local account is required.");
            string group = identity.User.AccountDomainSid.Value + "-513";
            return new Spec {
                Folder = folder, AppFolder = Path.Combine(Kit, "INTERLINKED-App"),
                AuditPath = Path.Combine(Kit, "MAGIX-Media-Audit.json"),
                WorkerPath = Path.Combine(Kit, @"INTERLINKED-Desktop\INTERLINKED.Master.Worker.exe"),
                SensorPath = Path.Combine(folder, "INTERLINKED.Sensor.Startup.exe"),
                SetupPath = Path.Combine(folder, "INTERLINKED.Cooler.Startup.Setup.AclFix.exe"),
                BeforeHash = "8017d6093506d045b7bb42c05ac0cf51ef6e048126c3a5a4e8d3058b7e462239",
                ExpectedAfterHash = "cf67eb99f587da80d94845f073f032ba1caafc83001a83cc690abb8dc4428584",
                BeforeAppHash = Backend, NewAppHash = Backend, BeforeWorkerHash = PriorWorker, WorkerHash = Worker,
                SealHash = "3f8cce02721fc401512c5f512881335827df46f54b8781827ff89ab74b11d4b1",
                ConfigHash = "b6ff826d857bb05bbba0ed874a733429c0f78f41ac696cfed128fcbd33c5cd7b",
                DesktopSealHash = DesktopSeal,
                SensorHash = "2cd01d7ca46b54be1328d7f960b5a4cfcea91095bdc3be839ba724d3d777a208",
                SetupHash = "e94aaeb6bfe5474a35c21e81eb70a65125465759a7a0d70ea44927f39ee43935",
                Machine = Environment.MachineName, UserName = Environment.UserName, UserSid = identity.User.Value,
                FolderSddl = "O:BAG:" + group + "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)",
                FileSddl = "O:BAG:" + group + "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;BU)",
                RequireProtected = true,
                Members = new[] {
                    "ai_bridge.py", "interlinked_ai.py", "interlinked_ai_bridge.py", "interlinked_ai_context.py",
                    "interlinked_ai_ipc.py", "interlinked_ai_node.py", "interlinked_ai_workspaces.py", "interlinked_buddy.py",
                    "interlinked_configuration.py", "interlinked_controller.py", "interlinked_gui.py", "interlinked_history_gateway.py",
                    "interlinked_history_import.py", "interlinked_history_runtime.py", "interlinked_history_service.py", "interlinked_history_store.py",
                    "interlinked_hub.py", "interlinked_jobs.py", "interlinked_master.py", "interlinked_mw5.py",
                    "interlinked_stats.py", "interlinked_stats_process.py", "master_bridge.py", "master_hook.py",
                    "web/ai_context.js", "web/app.js", "web/index.html", "web/style.css"
                }
            };
        }
    }

    internal static void ValidatePublication(byte[] bytes)
    {
        Need(bytes != null && bytes.Length > 0 && bytes.Length <= 1048576, "Publication receipt size differs.");
        // Both UTF-8 encodings occur with Windows PowerShell 5.1 publishers.
        if (bytes.Length >= 3 && bytes[0] == 0xef && bytes[1] == 0xbb && bytes[2] == 0xbf)
            bytes = bytes.Skip(3).ToArray();
        var publication = Object(bytes);
        Need(publication != null && Equals(publication["format"], "interlinked-cooler-publication-receipt-v1") &&
            Equals(publication["status"], "COOLER_PUBLISHED_HASH_VERIFIED") && Equals(publication["apply"], true) &&
            Equals(publication["verifiedPlanFiles"], 42) && publication["failure"] == null &&
            Equals(publication["projectFilesWritten"], false) && Equals(publication["workspaceStateWritten"], false) &&
            Equals(publication["approvedVioletUnchanged"], true) && Equals(publication["guiAndLaunchersUnchanged"], true) &&
            Equals(publication["guiSealFormat"], "interlinked-gui-checksums-v11"),
            "A successful verified apply receipt for this release is required.");
        var files = publication["files"] as System.Collections.IList;
        Need(files != null && files.Count == 2, "Expected both published desktop targets.");
        var expected = new Dictionary<string, string[]>(StringComparer.Ordinal) {
            { "INTERLINKED-Desktop/INTERLINKED.Master.Worker.exe", new[] { PriorWorker, Worker } },
            { "INTERLINKED-Desktop/DESKTOP-CHECKSUMS.json", new[] { PriorDesktopSeal, DesktopSeal } }
        };
        foreach (object value in files) {
            var file = value as Dictionary<string, object>;
            Need(file != null && file["path"] is string, "Invalid publication target.");
            string path = (string)file["path"];
            string[] pins;
            Need(expected.TryGetValue(path, out pins) && Equals(file["beforeSha256"], pins[0]) &&
                Equals(file["sha256"], pins[1]) && Equals(file["unchanged"], false), "Publication target or generation differs.");
            expected.Remove(path);
        }
        Need(expected.Count == 0, "Missing a reviewed target.");
    }

    static void PinOwnerAndVendor(Locks held)
    {
        string state = Path.Combine(Kit, "INTERLINKED-GUI-State");
        Pin(held.File(Path.Combine(state, "OWNER.json"), false), "fa1b44ac905073148d0c957a195cb0874ce270264d4e83698797343ff131eaea");
        string vendor = Path.Combine(ProgramFiles, "TRCCCAP");
        Pin(held.File(Path.Combine(vendor, "HWINFO.exe"), false), SensorExe);
        Pin(held.File(Path.Combine(vendor, "HWiNFO64.dll"), false), SensorDll);
    }

    static void AssertIdle()
    {
        string backend = Path.Combine(Kit, @"INTERLINKED-App\interlinked_gui.py");
        using (var search = new System.Management.ManagementObjectSearcher("SELECT Name,CommandLine FROM Win32_Process"))
        using (var rows = search.Get()) {
            foreach (System.Management.ManagementObject process in rows) using (process) {
                string name = (string)process["Name"], command = (string)process["CommandLine"];
                Need(!String.Equals(name, "INTERLINKED.Master.Worker.exe", StringComparison.OrdinalIgnoreCase) &&
                    !String.Equals(name, "INTERLINKED.exe", StringComparison.OrdinalIgnoreCase) &&
                    !System.Text.RegularExpressions.Regex.IsMatch(name ?? "", @"^(TRCC.*|USBLCDNEW)\.exe$", System.Text.RegularExpressions.RegexOptions.IgnoreCase | System.Text.RegularExpressions.RegexOptions.CultureInvariant) &&
                    (command == null || command.IndexOf(backend, StringComparison.OrdinalIgnoreCase) < 0),
                    "Close the INTERLINKED interface and competing display writers before updating its startup binding.");
            }
        }
    }

    public static Result VerifyEnrollment()
    {
        CheckToken(false);
        using (var held = new Locks()) {
            PinOwnerAndVendor(held);
            Result result = Execute(ProductionSpec(), false, null);
            if (result.Status == "PREFLIGHT_PASS") result.Status = "PREVIOUS_BINDING";
            return result;
        }
    }

    public static Result UpgradeEnrollment(bool apply, byte[] publication)
    {
        CheckToken(apply);
        ValidatePublication(publication);
        var spec = ProductionSpec();
        using (var held = new Locks()) {
            PinOwnerAndVendor(held);
            Result current = Execute(spec, false, null);
            if (current.Status == "ALREADY_BOUND") return current;
            held.File(Path.Combine(Kit, @"INTERLINKED-GUI-State\.gui-instance.lock"), true, 0);
            AssertIdle();
            // A new display process during the write triggers the core's exact rollback.
            Result result = Execute(spec, apply, apply ? (Action)AssertIdle : null);
            if (!apply) AssertIdle();
            return result;
        }
    }
}
