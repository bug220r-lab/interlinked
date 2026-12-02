// Verified in-place startup record update for the Violet cooler renderer.
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Web.Script.Serialization;
using Microsoft.Win32.SafeHandles;

public static partial class StartupBinding
{
    internal sealed class Spec {
        public string Folder, AppFolder, AuditPath, WorkerPath, SensorPath, SetupPath;
        public string BeforeHash, BeforeAppHash, NewAppHash, SealHash, BeforeWorkerHash, WorkerHash, ConfigHash, DesktopSealHash, SensorHash, SetupHash;
        public string FolderSddl, FileSddl, Machine, UserName, UserSid, ExpectedAfterHash;
        public bool RequireProtected;
        public string[] Members;
    }
    public sealed class Result {
        public string Status, BeforeSha256, AfterSha256, AppSha256, SealSha256, Backup, StartupIdentity, StartupSddl, Machine, UserSid, Utc;
        public int VerifiedGuiFiles;
        public bool OnlyAppHashChanged, OnlyBindingsChanged, WorkerBindingChanged, TasksChanged, RegistryChanged, SensorChanged, WorkerChanged;
    }
    [StructLayout(LayoutKind.Sequential)] struct Info {
        public uint Attributes, CreationLow, CreationHigh, AccessLow, AccessHigh, WriteLow, WriteHigh;
        public uint Volume, SizeHigh, SizeLow, Links, IndexHigh, IndexLow;
    }
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetFileInformationByHandle(SafeFileHandle handle, out Info value);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] static extern bool CreateHardLink(string link, string existing, IntPtr security);
    internal static void FixtureHardlink(string link, string existing) { if(!CreateHardLink(link,existing,IntPtr.Zero))throw new System.ComponentModel.Win32Exception(); }
    static void Need(bool value,string message) { if(!value)throw new InvalidOperationException(message); }
    static JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength=1048576 };
    public static string Hash(byte[] bytes) { using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant(); }
    static string StreamHash(FileStream file) { file.Position=0; using(var h=SHA256.Create()){var result=BitConverter.ToString(h.ComputeHash(file)).Replace("-","").ToLowerInvariant();file.Position=0;return result;} }
    static string Identity(SafeFileHandle handle) { Info i;Need(GetFileInformationByHandle(handle,out i),"Cannot read file identity.");return i.Volume.ToString("x8")+":"+i.IndexHigh.ToString("x8")+i.IndexLow.ToString("x8"); }
    static void OrdinaryHandle(SafeFileHandle handle,bool directory) {
        Info i;Need(GetFileInformationByHandle(handle,out i),"Cannot read file attributes.");
        Need((i.Attributes&0x441400)==0 && (((i.Attributes&16)!=0)==directory),"Linked, offline or non-ordinary path refused.");
        if(!directory)Need(i.Links==1,"Shared/hardlinked files are refused.");
    }
    static string Absolute(string path) {
        Need(!String.IsNullOrEmpty(path) && Path.IsPathRooted(path) && !path.StartsWith(@"\\") && !path.Substring(Path.GetPathRoot(path).Length).Contains(":"),"Ordinary absolute local path required.");
        string full=Path.GetFullPath(path);Need(String.Equals(full,path,StringComparison.OrdinalIgnoreCase),"Canonical absolute path required.");return full;
    }
    static string Sddl(string path,bool directory) {
        FileSystemSecurity acl=directory?(FileSystemSecurity)Directory.GetAccessControl(path):File.GetAccessControl(path);
        return acl.GetSecurityDescriptorSddlForm(AccessControlSections.Access|AccessControlSections.Owner|AccessControlSections.Group);
    }
    static void CheckAcl(string path,bool directory,string expected,bool requireProtected) {
        Need(Sddl(path,directory)==expected,"Exact ACL/owner differs: "+path);
        if(!requireProtected)return;
        FileSystemSecurity acl=directory?(FileSystemSecurity)Directory.GetAccessControl(path):File.GetAccessControl(path);
        string owner=acl.GetOwner(typeof(SecurityIdentifier)).Value;
        Need(acl.AreAccessRulesProtected && (owner=="S-1-5-18"||owner=="S-1-5-32-544"),"Startup ownership/protection differs.");
        const FileSystemRights writes=FileSystemRights.Write|FileSystemRights.Delete|FileSystemRights.DeleteSubdirectoriesAndFiles|FileSystemRights.ChangePermissions|FileSystemRights.TakeOwnership;
        foreach(FileSystemAccessRule rule in acl.GetAccessRules(true,true,typeof(SecurityIdentifier))) {
            string sid=rule.IdentityReference.Value;
            Need(rule.AccessControlType!=AccessControlType.Allow || sid=="S-1-5-18" || sid=="S-1-5-32-544" || (rule.FileSystemRights&writes)==0,"Untrusted startup write access.");
        }
    }
    sealed class Locks:IDisposable {
        List<IDisposable> held=new List<IDisposable>();HashSet<string> directories=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        public void Directories(string path) {
            var chain=new List<string>();for(string p=Absolute(path);p!=null;p=Path.GetDirectoryName(p))chain.Add(p);
            chain.Reverse();
            foreach(string p in chain)if(directories.Add(p)){
                // Directory handles deny DELETE so ancestors cannot be renamed
                // or exchanged while dependent files are verified and updated.
                var h=CreateFile(p,0x80,3,IntPtr.Zero,3,0x02200000,IntPtr.Zero);
                if(h.IsInvalid){h.Dispose();throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());}
                held.Add(h);OrdinaryHandle(h,true);
            }
        }
        public FileStream File(string path,bool writable,uint share=1) {
            path=Absolute(path);Directories(Path.GetDirectoryName(path));
            var h=CreateFile(path,writable?0xc0000000u:0x80000000u,share,IntPtr.Zero,3,0x00200000,IntPtr.Zero);
            if(h.IsInvalid){h.Dispose();throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());}
            try{OrdinaryHandle(h,false);var stream=new FileStream(h,writable?FileAccess.ReadWrite:FileAccess.Read);held.Add(stream);return stream;}catch{h.Dispose();throw;}
        }
        public void Dispose(){for(int i=held.Count-1;i>=0;i--)held[i].Dispose();}
    }
    static byte[] Bytes(FileStream stream,int maximum) {
        Need(stream.Length<=maximum,"File exceeds verification bound.");stream.Position=0;var result=new byte[(int)stream.Length];int position=0;
        while(position<result.Length){int count=stream.Read(result,position,result.Length-position);Need(count>0,"Unexpected file truncation.");position+=count;}stream.Position=0;return result;
    }
    static void Pin(FileStream stream,string hash) { Need(System.Text.RegularExpressions.Regex.IsMatch(hash??"","^[a-f0-9]{64}$"),"An exact reviewed SHA256 is required.");Need(StreamHash(stream)==hash,"Delivered dependency hash differs."); }
    static Dictionary<string,object> Object(byte[] data) { return Json.Deserialize<Dictionary<string,object>>(new UTF8Encoding(false,true).GetString(data)); }
    static void Semantics(Dictionary<string,object> record,Spec s,bool current) {
        string[] fields={"format","enabled","machine","user","userSid","appSha256","workerSha256","sensorSha256","setupFile","previousSetupSha256"};
        Need(record.Keys.OrderBy(x=>x).SequenceEqual(fields.OrderBy(x=>x)),"Startup semantic fields differ.");
        Need((string)record["format"]=="interlinked-cooler-startup-v1" && record["enabled"] is bool && (bool)record["enabled"] && (string)record["machine"]==s.Machine && (string)record["user"]==s.UserName && (string)record["userSid"]==s.UserSid,"Startup identity/opt-in differs.");
        Need((string)record["appSha256"]==(current?s.NewAppHash:s.BeforeAppHash) && (string)record["workerSha256"]==(current?s.WorkerHash:s.BeforeWorkerHash) && (string)record["sensorSha256"]==s.SensorHash && (string)record["setupFile"]==Path.GetFileName(s.SetupPath),"Startup pins differ.");
    }
    static byte[] ReplaceHash(byte[] before,Spec s) {
        string changed=new UTF8Encoding(false,true).GetString(before);
        foreach(var field in new[]{new[]{"appSha256",s.BeforeAppHash,s.NewAppHash},new[]{"workerSha256",s.BeforeWorkerHash,s.WorkerHash}}) {
            var matches=System.Text.RegularExpressions.Regex.Matches(changed,"\""+field[0]+"\"\\s*:\\s*\"([a-f0-9]{64})\"");
            Need(matches.Count==1 && matches[0].Groups[1].Value==field[1],"Unique original binding required: "+field[0]);
            var group=matches[0].Groups[1];changed=changed.Substring(0,group.Index)+field[2]+changed.Substring(group.Index+group.Length);
        }
        byte[] after=new UTF8Encoding(false).GetBytes(changed);Need(before.Length==after.Length,"Only same-length hash substitutions are supported.");
        var original=Object(before);var updated=Object(after);updated["appSha256"]=original["appSha256"];updated["workerSha256"]=original["workerSha256"];
        Need(Json.Serialize(original)==Json.Serialize(updated),"Other startup semantic fields changed.");return after;
    }
    static void Backup(string path,byte[] before,string sddl) {
        var acl=new FileSecurity();acl.SetSecurityDescriptorSddlForm(sddl,AccessControlSections.Access|AccessControlSections.Owner|AccessControlSections.Group);
        using(var file=new FileStream(path,FileMode.CreateNew,FileSystemRights.Read|FileSystemRights.Write,FileShare.Read,4096,FileOptions.WriteThrough,acl)) {
            OrdinaryHandle(file.SafeFileHandle,false);file.Write(before,0,before.Length);file.Flush(true);Need(StreamHash(file)==Hash(before),"Backup readback differs.");
            Need(Sddl(path,false)==sddl,"Backup ACL differs.");
        }
    }
    internal static Result Execute(Spec s,bool apply,Action afterWrite) {
        Need(s.Members!=null && s.Members.Length==28 && s.Members.Distinct().Count()==s.Members.Length,"Exact 28 reviewed GUI members required.");
        Need(System.Text.RegularExpressions.Regex.IsMatch(s.NewAppHash??"","^[a-f0-9]{64}$") && System.Text.RegularExpressions.Regex.IsMatch(s.WorkerHash??"","^[a-f0-9]{64}$") && (s.NewAppHash!=s.BeforeAppHash || s.WorkerHash!=s.BeforeWorkerHash),"Freeze the reviewed new app SHA256 before use.");
        string recordPath=Path.Combine(Absolute(s.Folder),"startup.json");
        using(var locks=new Locks()) {
            locks.Directories(s.Folder);CheckAcl(s.Folder,true,s.FolderSddl,s.RequireProtected);
            var startup=locks.File(recordPath,apply);CheckAcl(recordPath,false,s.FileSddl,s.RequireProtected);
            string identity=Identity(startup.SafeFileHandle);byte[] before=Bytes(startup,8192);string observed=Hash(before);bool current=observed==s.ExpectedAfterHash;Need(current || observed==s.BeforeHash,"Original startup bytes changed; preserved.");Semantics(Object(before),s,current);
            var sealStream=locks.File(Path.Combine(Absolute(s.AppFolder),"GUI-CHECKSUMS.json"),false);Pin(sealStream,s.SealHash);
            var seal=Object(Bytes(sealStream,1048576));Need(seal.ContainsKey("format") && (string)seal["format"]=="interlinked-gui-checksums-v11","Delivered GUI v11 seal required.");
            var files=seal["files"] as Dictionary<string,object>;Need(files!=null && files.Keys.OrderBy(x=>x).SequenceEqual(s.Members.OrderBy(x=>x)),"Exact GUI v11 member set required.");
            foreach(string rel in s.Members){Need(!Path.IsPathRooted(rel) && !rel.Contains("\\") && !rel.Contains(":") && !rel.Split('/').Any(x=>x==".."||x=="."||x==""),"Invalid reviewed GUI member.");Pin(locks.File(Path.Combine(s.AppFolder,rel.Replace('/',Path.DirectorySeparatorChar)),false),(string)files[rel]);}
            Need((string)files["interlinked_master.py"]==s.NewAppHash,"GUI seal does not bind the new master backend.");
            if(seal.ContainsKey("auditSha256") && seal["auditSha256"]!=null && (string)seal["auditSha256"]!="")Pin(locks.File(Absolute(s.AuditPath),false),(string)seal["auditSha256"]);
            string desktopFolder=Path.GetDirectoryName(Absolute(s.WorkerPath));
            var desktopSeal=locks.File(Path.Combine(desktopFolder,"DESKTOP-CHECKSUMS.json"),false);Pin(desktopSeal,s.DesktopSealHash);
            var desktop=Object(Bytes(desktopSeal,1048576));Need(desktop.ContainsKey("format") && (string)desktop["format"]=="interlinked-desktop-checksums-v1","Reviewed desktop seal required.");
            var desktopFiles=desktop["files"] as Dictionary<string,object>;
            string[] desktopNames={"INTERLINKED.exe","INTERLINKED.exe.config","INTERLINKED.Master.Worker.exe","INTERLINKED.Master.Worker.exe.config","Violet.png","Microsoft.Web.WebView2.Core.dll","Microsoft.Web.WebView2.WinForms.dll","WebView2Loader.dll","WebView2-LICENSE.txt","WebView2-NOTICE.txt"};
            Need(desktopFiles!=null && desktopFiles.Keys.OrderBy(x=>x).SequenceEqual(desktopNames.OrderBy(x=>x)),"Exact desktop payload set required.");
            Need((string)desktopFiles["INTERLINKED.Master.Worker.exe"]==s.WorkerHash && (string)desktopFiles["INTERLINKED.Master.Worker.exe.config"]==s.ConfigHash,"Desktop worker/config bindings differ.");
            foreach(string name in desktopNames)Pin(locks.File(Path.Combine(desktopFolder,name),false),(string)desktopFiles[name]);
            Pin(locks.File(Absolute(s.WorkerPath),false),s.WorkerHash);Pin(locks.File(Absolute(s.SensorPath),false),s.SensorHash);Pin(locks.File(Absolute(s.SetupPath),false),s.SetupHash);
            CheckAcl(s.SensorPath,false,Sddl(s.SensorPath,false),s.RequireProtected);CheckAcl(s.SetupPath,false,Sddl(s.SetupPath,false),s.RequireProtected);
            byte[] after=current?before:ReplaceHash(before,s);string afterHash=Hash(after);
            Need((!s.RequireProtected && String.IsNullOrEmpty(s.ExpectedAfterHash)) || afterHash==s.ExpectedAfterHash,"Prospective startup hash differs; original preserved.");
            var result=new Result{Status=current?"ALREADY_BOUND":apply?"APPLIED":"PREFLIGHT_PASS",BeforeSha256=observed,AfterSha256=afterHash,AppSha256=s.NewAppHash,SealSha256=s.SealHash,StartupIdentity=identity,StartupSddl=s.FileSddl,Machine=s.Machine,UserSid=s.UserSid,Utc=DateTime.UtcNow.ToString("o"),VerifiedGuiFiles=s.Members.Length,OnlyAppHashChanged=s.BeforeWorkerHash==s.WorkerHash,OnlyBindingsChanged=true,WorkerBindingChanged=s.BeforeWorkerHash!=s.WorkerHash};
            if(current||!apply)return result;
            string backup=recordPath+".before-app-worker-binding-"+DateTime.UtcNow.ToString("yyyyMMddTHHmmssfffZ")+"-"+Guid.NewGuid().ToString("N");
            Backup(backup,before,s.FileSddl);result.Backup=backup;
            try {
                CheckAcl(s.Folder,true,s.FolderSddl,s.RequireProtected);CheckAcl(recordPath,false,s.FileSddl,s.RequireProtected);
                Need(Hash(Bytes(startup,8192))==s.BeforeHash && Identity(startup.SafeFileHandle)==identity,"Startup changed before write.");
                // Same file, same size, same ACL/owner. All dependency and
                // ancestor handles stay held across write and readback.
                startup.Position=0;startup.Write(after,0,after.Length);startup.Flush(true);
                if(afterWrite!=null)afterWrite(); // Internal fixture fault injection only.
                Need(Hash(Bytes(startup,8192))==afterHash && Identity(startup.SafeFileHandle)==identity,"Startup readback differs.");
                CheckAcl(s.Folder,true,s.FolderSddl,s.RequireProtected);CheckAcl(recordPath,false,s.FileSddl,s.RequireProtected);
            } catch(Exception original) {
                try{startup.Position=0;startup.Write(before,0,before.Length);startup.SetLength(before.Length);startup.Flush(true);Need(Hash(Bytes(startup,8192))==s.BeforeHash && Identity(startup.SafeFileHandle)==identity,"Rollback bytes/identity differs.");CheckAcl(recordPath,false,s.FileSddl,s.RequireProtected);}
                catch(Exception rollback){throw new AggregateException("ROLLBACK REQUIRES REVIEW. Exact original backup: "+backup,original,rollback);}
                throw new InvalidOperationException("Re-enrollment failed; exact original startup bytes restored. Backup: "+backup,original);
            }
            return result;
        }
    }
}
