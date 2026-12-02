using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Web.Script.Serialization;

// Compiled into the same test assembly as the reviewed startup-binding core.
// All file mutations target unique disposable fixture directories.
internal static class StartupSetupFixture
{
    private static readonly List<string> checks = new List<string>();
    private static readonly JavaScriptSerializer json = new JavaScriptSerializer();
    private static readonly string[] gui = {
        "ai_bridge.py","interlinked_ai.py","interlinked_ai_bridge.py","interlinked_ai_context.py",
        "interlinked_ai_ipc.py","interlinked_ai_node.py","interlinked_ai_workspaces.py","interlinked_buddy.py",
        "interlinked_configuration.py","interlinked_controller.py","interlinked_gui.py","interlinked_history_gateway.py",
        "interlinked_history_import.py","interlinked_history_runtime.py","interlinked_history_service.py",
        "interlinked_history_store.py","interlinked_hub.py","interlinked_jobs.py","interlinked_master.py",
        "interlinked_mw5.py","interlinked_stats.py","interlinked_stats_process.py","master_bridge.py",
        "master_hook.py","web/ai_context.js","web/app.js","web/index.html","web/style.css"
    };
    private static readonly string[] desktop = {
        "INTERLINKED.exe","INTERLINKED.exe.config","INTERLINKED.Master.Worker.exe","INTERLINKED.Master.Worker.exe.config",
        "Violet.png","Microsoft.Web.WebView2.Core.dll","Microsoft.Web.WebView2.WinForms.dll",
        "WebView2Loader.dll","WebView2-LICENSE.txt","WebView2-NOTICE.txt"
    };
    private const AccessControlSections Sections = AccessControlSections.Access | AccessControlSections.Owner | AccessControlSections.Group;
    private static string root;
    private static readonly UTF8Encoding encoding = new UTF8Encoding(false);
    private static string Hash(string path) { return StartupBinding.Hash(File.ReadAllBytes(path)); }
    private static void Need(bool ok, string label) { if (!ok) throw new Exception(label); checks.Add(label); }

    private static Dictionary<string,string> Payload(string directory, string[] names) {
        var files = new Dictionary<string,string>();
        foreach (string member in names) {
            string path = Path.Combine(directory,member.Replace('/',Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            File.WriteAllText(path,"Nonexecutable fixture bytes for " + member,encoding);
            files.Add(member,Hash(path));
        }
        return files;
    }
    private static string WriteJson(string directory, string name, object value) {
        string path = Path.Combine(directory,name);
        File.WriteAllText(path,json.Serialize(value),encoding);
        return Hash(path);
    }
    private sealed class Case {
        internal StartupBinding.Spec spec;
        internal string record;
        internal byte[] before;
        internal Case() {
            string place = Path.Combine(root,Guid.NewGuid().ToString("N"));
            string protectedDir = Path.Combine(place,"protected");
            string app = Path.Combine(place,"app");
            string kit = Path.Combine(place,"desktop");
            Directory.CreateDirectory(protectedDir);
            var members = Payload(app,gui);
            var desk = Payload(kit,desktop);
            var s = new StartupBinding.Spec();
            s.Folder=protectedDir; s.AppFolder=app; s.Members=gui.ToArray();
            s.Machine="TEST-WORKSTATION"; s.UserName="fixture-user"; s.UserSid=WindowsIdentity.GetCurrent().User.Value;
            s.BeforeAppHash=members["interlinked_master.py"]; s.NewAppHash=s.BeforeAppHash;
            s.BeforeWorkerHash=new string('1',64); s.WorkerHash=desk["INTERLINKED.Master.Worker.exe"];
            s.WorkerPath=Path.Combine(kit,"INTERLINKED.Master.Worker.exe");
            s.ConfigHash=desk["INTERLINKED.Master.Worker.exe.config"];
            s.AuditPath=Path.Combine(place,"audit.json");
            File.WriteAllText(s.AuditPath,"{}",encoding);
            s.SealHash=WriteJson(app,"GUI-CHECKSUMS.json",new {format="interlinked-gui-checksums-v11", files=members, auditSha256=Hash(s.AuditPath)});
            s.DesktopSealHash=WriteJson(kit,"DESKTOP-CHECKSUMS.json",new {format="interlinked-desktop-checksums-v1", files=desk});
            s.SensorPath=Path.Combine(protectedDir,"sensor.exe"); s.SetupPath=Path.Combine(protectedDir,"setup.exe");
            File.WriteAllText(s.SensorPath,"sensor fixture",encoding); File.WriteAllText(s.SetupPath,"setup fixture",encoding);
            s.SensorHash=Hash(s.SensorPath); s.SetupHash=Hash(s.SetupPath);
            record=Path.Combine(protectedDir,"startup.json");
            before=encoding.GetBytes(json.Serialize(new {
                format="interlinked-cooler-startup-v1", enabled=true, machine=s.Machine, user=s.UserName, userSid=s.UserSid,
                appSha256=s.BeforeAppHash, workerSha256=s.BeforeWorkerHash, sensorSha256=s.SensorHash,
                setupFile=Path.GetFileName(s.SetupPath), previousSetupSha256=new string('2',64)
            }));
            var security=new FileSecurity();
            security.SetAccessRuleProtection(true,false);
            security.AddAccessRule(new FileSystemAccessRule(WindowsIdentity.GetCurrent().User,FileSystemRights.FullControl,AccessControlType.Allow));
            using(var f=new FileStream(record,FileMode.CreateNew,FileSystemRights.Read|FileSystemRights.Write,FileShare.Read,4096,FileOptions.None,security)){
                f.Write(before,0,before.Length);
            }
            s.BeforeHash=Hash(record);
            s.ExpectedAfterHash=StartupBinding.Hash(encoding.GetBytes(encoding.GetString(before).Replace(s.BeforeWorkerHash,s.WorkerHash)));
            s.FolderSddl=Directory.GetAccessControl(s.Folder,Sections).GetSecurityDescriptorSddlForm(Sections);
            s.FileSddl=File.GetAccessControl(record,Sections).GetSecurityDescriptorSddlForm(Sections);
            spec=s;
        }
        internal string[] Backups() { return Directory.GetFiles(spec.Folder,"startup.json.before-*"); }
    }

    private static void Refuse(string reason, Action<Case> alter) {
        var c=new Case(); alter(c);
        byte[] current=File.ReadAllBytes(c.record);
        bool denied=false;
        try { StartupBinding.Execute(c.spec,true,null); }
        catch (Exception) { denied=true; }
        Need(denied && File.ReadAllBytes(c.record).SequenceEqual(current) && c.Backups().Length==0,reason);
    }
    private static void Upgrade() {
        var c=new Case();
        var pre=StartupBinding.Execute(c.spec,false,null);
        Need(pre.Status=="PREFLIGHT_PASS" && pre.AfterSha256==c.spec.ExpectedAfterHash && pre.VerifiedGuiFiles==28,"Preflight computes the exact upgraded binding");
        Need(c.Backups().Length==0 && File.ReadAllBytes(c.record).SequenceEqual(c.before),"Preflight preserves the original bytes");
        var result=StartupBinding.Execute(c.spec,true,null);
        Need(result.Status=="APPLIED" && result.WorkerBindingChanged && result.OnlyBindingsChanged,"Upgrade applies only the worker binding");
        Need(Hash(c.record)==c.spec.ExpectedAfterHash && pre.StartupIdentity==result.StartupIdentity,"Post-upgrade hash and file identity match");
        Need(c.Backups().Length==1 && File.ReadAllBytes(result.Backup).SequenceEqual(c.before),"Upgrade makes an exact backup");
        Need(File.GetAccessControl(c.record,Sections).GetSecurityDescriptorSddlForm(Sections)==c.spec.FileSddl,"Upgrade preserves the record ACL");
        var age=File.GetLastWriteTimeUtc(c.record);
        foreach(bool apply in new[]{false,true}) {
            var repeat=StartupBinding.Execute(c.spec,apply,delegate{throw new Exception("Duplicate write");});
            Need(repeat.Status=="ALREADY_BOUND" && repeat.Backup==null && c.Backups().Length==1
                 && File.GetLastWriteTimeUtc(c.record)==age && Hash(c.record)==c.spec.ExpectedAfterHash,
                 apply?"A repeated apply revalidates and leaves the bound record untouched":"Preflight recognizes an already-bound kit");
        }
        File.AppendAllText(Path.Combine(Path.GetDirectoryName(c.spec.WorkerPath),"Violet.png"),"drift");
        bool denied=false;try{StartupBinding.Execute(c.spec,true,null);}catch(Exception){denied=true;}
        Need(denied && c.Backups().Length==1 && Hash(c.record)==c.spec.ExpectedAfterHash,"An already-bound record does not conceal later companion drift");
    }
    private static void InterruptedUpgrade() {
        var c=new Case();
        bool injected=false, caught=false;
        try { StartupBinding.Execute(c.spec,true,delegate {injected=true;throw new IOException("Fixture interruption");}); }
        catch (InvalidOperationException) { caught=true; }
        Need(injected && caught && Hash(c.record)==c.spec.BeforeHash && c.Backups().Length==1,"Fault after write restores the original record");
        Need(StartupBinding.Execute(c.spec,true,null).Status=="APPLIED","Retry after rollback succeeds");
    }
    private static Dictionary<string,object> Receipt() {
        var worker=new Dictionary<string,object>{
            {"path","INTERLINKED-Desktop/INTERLINKED.Master.Worker.exe"},{"unchanged",false},
            {"beforeSha256","dbbb3f2fa3c6379f9e2d7dbba4c54302bfd8098d400ce59552fc5718f7612ae5"},
            {"sha256","1c58b54eef7facb98784a9a43e5ef4364318d50caf83ba61d934d750ee1a2efd"}};
        var seal=new Dictionary<string,object>{
            {"path","INTERLINKED-Desktop/DESKTOP-CHECKSUMS.json"},{"unchanged",false},
            {"beforeSha256","e84c9be7628913518a67952d562192e537893f3e9e1167cd33b923b868d0549a"},
            {"sha256","8bffc60ee101dbddea52f6d9561dcd7b502c70805559646b6777284161814e17"}};
        return new Dictionary<string,object>{
            {"format","interlinked-cooler-publication-receipt-v1"},{"status","COOLER_PUBLISHED_HASH_VERIFIED"},
            {"runId","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},{"apply",true},{"failure",null},
            {"startedUtc","2026-12-01T12:00:00Z"},{"finishedUtc","2026-12-01T12:00:01Z"},{"verifiedPlanFiles",42},
            {"projectFilesWritten",false},{"workspaceStateWritten",false},{"approvedVioletUnchanged",true},
            {"guiAndLaunchersUnchanged",true},{"guiSealFormat","interlinked-gui-checksums-v11"},{"files",new[]{worker,seal}}};
    }
    private static void RejectReceipt(string reason,Action<Dictionary<string,object>> alter) {
        var receipt=Receipt();alter(receipt);bool denied=false;
        try{StartupBinding.ValidatePublication(encoding.GetBytes(json.Serialize(receipt)));}catch(Exception){denied=true;}
        Need(denied,reason);
    }
    private static Dictionary<string,object>[] Rows(Dictionary<string,object> receipt) {
        return (Dictionary<string,object>[])receipt["files"];
    }
    private static void PublicationAdmission() {
        StartupBinding.ValidatePublication(encoding.GetBytes(json.Serialize(Receipt())));
        Need(true,"The exact two-file publication is admitted by the release receipt parser");
        RejectReceipt("A mock preflight cannot authorize enrollment",r=>r["apply"]=false);
        RejectReceipt("A stopped publication cannot authorize enrollment",r=>r["status"]="PUBLICATION_STOPPED");
        RejectReceipt("A partial verification count is refused",r=>r["verifiedPlanFiles"]=41);
        RejectReceipt("A failed publication is refused",r=>r["failure"]="synthetic failure");
        RejectReceipt("An inconsistent project-write claim is refused",r=>r["projectFilesWritten"]=true);
        RejectReceipt("An inconsistent workspace-write claim is refused",r=>r["workspaceStateWritten"]=true);
        RejectReceipt("An inconsistent artwork-integrity claim is refused",r=>r["approvedVioletUnchanged"]=false);
        RejectReceipt("An inconsistent launcher-integrity claim is refused",r=>r["guiAndLaunchersUnchanged"]=false);
        RejectReceipt("An unexpected GUI seal format is refused",r=>r["guiSealFormat"]="interlinked-gui-checksums-other");
        RejectReceipt("A duplicate worker record cannot replace the seal record",r=>r["files"]=new[]{Rows(r)[0],Rows(r)[0]});
        RejectReceipt("A foreign release member is refused",r=>Rows(r)[0]["path"]="INTERLINKED-Desktop/Other.exe");
        RejectReceipt("An unexpected previous worker is refused",r=>Rows(r)[0]["beforeSha256"]=new string('3',64));
        RejectReceipt("An unexpected published worker is refused",r=>Rows(r)[0]["sha256"]=new string('4',64));
        RejectReceipt("An unchanged worker cannot represent this upgrade",r=>Rows(r)[0]["unchanged"]=true);
        RejectReceipt("An extra changed file is refused",r=>r["files"]=new[]{Rows(r)[0],Rows(r)[1],Rows(r)[1]});
    }
    public static int Main(string[] args) {
        if (args.Length!=1 || new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator)) return 2;
        try {
            root=Path.GetFullPath(args[0]);
            if (Directory.Exists(root)||File.Exists(root)) throw new IOException("Use a new disposable directory.");
            Directory.CreateDirectory(root);
            PublicationAdmission(); Upgrade(); InterruptedUpgrade();
            Refuse("Foreign account is preserved",c=>c.spec.UserName="different-user");
            Refuse("Foreign SID is preserved",c=>c.spec.UserSid="S-1-5-18");
            Refuse("Foreign machine is preserved",c=>c.spec.Machine="OTHER-FIXTURE");
            Refuse("An unrecognized original record is preserved",c=>c.spec.BeforeHash=new string('0',64));
            Refuse("A user-owned directory cannot stand in for a protected enrollment",c=>c.spec.RequireProtected=true);
            Refuse("Explicit opt-out is preserved",c=>{File.WriteAllText(c.record,encoding.GetString(c.before).Replace("\"enabled\":true","\"enabled\":false"),encoding);c.spec.BeforeHash=Hash(c.record);});
            Refuse("Unexpected worker is refused",c=>File.AppendAllText(c.spec.WorkerPath,"changed"));
            Refuse("Unexpected runtime configuration is refused",c=>File.AppendAllText(c.spec.WorkerPath+".config","changed"));
            Refuse("Unexpected desktop asset is refused",c=>File.AppendAllText(Path.Combine(Path.GetDirectoryName(c.spec.WorkerPath),"Violet.png"),"changed"));
            Refuse("Unexpected backend is refused",c=>File.AppendAllText(Path.Combine(c.spec.AppFolder,"interlinked_master.py"),"changed"));
            Refuse("An incomplete GUI inventory is refused",c=>c.spec.Members=new[]{"interlinked_master.py"});
            Refuse("Audit payload drift is refused",c=>File.AppendAllText(c.spec.AuditPath,"changed"));
            Refuse("Sensor helper drift is refused",c=>File.AppendAllText(c.spec.SensorPath,"changed"));
            Refuse("Protected setup helper drift is refused",c=>File.AppendAllText(c.spec.SetupPath,"changed"));
            Refuse("An unexpected target digest is refused",c=>c.spec.ExpectedAfterHash=new string('a',64));
            Refuse("Extra hardlink to the startup record is refused",c=>StartupBinding.FixtureHardlink(Path.Combine(c.spec.Folder,"record-alias"),c.record));
            var owned=new Case();
            using(var owner=File.Open(owned.record,FileMode.Open,FileAccess.ReadWrite,FileShare.Read)) {
                bool denied=false;
                try { StartupBinding.Execute(owned.spec,true,null); }
                catch(System.ComponentModel.Win32Exception err) { if(err.NativeErrorCode!=32 && err.NativeErrorCode!=33)throw; denied=true; }
                Need(denied && owned.Backups().Length==0,"An active file owner prevents a second writer");
            }
            Console.WriteLine(json.Serialize(new {status="PASS", checks=checks, fixtureCount=checks.Count, productionTouched=false}));
            return 0;
        } catch(Exception ex) { Console.Error.WriteLine(ex); return 1; }
    }
}
