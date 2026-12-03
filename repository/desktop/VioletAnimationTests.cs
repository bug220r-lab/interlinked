// Isolated embedded-art and observation-selection checks. Never enters Worker.Run.
using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Web.Script.Serialization;
namespace InterlinkedMaster {
 internal static class VioletAnimationTests {
  private static readonly List<string> checks=new List<string>();
  private static void Need(bool value,string label){if(!value)throw new Exception(label);checks.Add(label);}
  private static Dictionary<string,object> D(params object[] pairs){var d=new Dictionary<string,object>();for(int i=0;i<pairs.Length;i+=2)d[(string)pairs[i]]=pairs[i+1];return d;}
  private static string Utc(DateTime now){return now.ToString("o",CultureInfo.InvariantCulture);}
  private static Dictionary<string,object> State(DateTime now){return D("utc",Utc(now),"projects",new object[0],"lifecycleGraph",D("available",true,"observedAt",Utc(now),"nodes",new[]{D("nodeId","baseline","status","unknown","observedAt",Utc(now),"confidence","observed")}),"ai",D("available",true,"observedAt",Utc(now),"flows",new object[0],"activeCalls",new object[0]),"coolerDisplay",D("activityAvailable",true,"activityPartial",false));}
  private static void Ai(Dictionary<string,object> state,DateTime now,object[] flows,object[] calls){state["ai"]=D("available",true,"observedAt",Utc(now),"flows",flows,"activeCalls",calls);}
  private static void Graph(Dictionary<string,object> state,DateTime when,string status,string id="task"){state["lifecycleGraph"]=D("available",true,"observedAt",Utc(when),"nodes",new[]{D("nodeId",id,"status",status,"observedAt",Utc(when),"confidence","observed")});}
  private static void Voice(Dictionary<string,object> state,DateTime when,string channel="microphone_capture",string phase="listening"){Values.Obj(state["coolerDisplay"])["voiceActivity"]=D("available",true,"observedAt",Utc(when),"sources",new[]{D("origin","assistant_ui","source",channel,"phase",phase,"observedAt",Utc(when))});}
  private static void Connection(Dictionary<string,object> state,DateTime when,object request=null){if(request==null)request=7;state["display"]=D("requestId",request,"desiredConnected",true,"status","connecting","errorCode","transport_failed");Values.Obj(state["coolerDisplay"])["connectionActivity"]=D("source","cooler_transport","phase","reconnecting","requestId",request,"observedAt",Utc(when));}
  private static void Interrupted(Dictionary<string,object> state,DateTime when,string reporter="local_task"){state["violet"]=D("connected",true,"stale",false,"activity","interrupted","reporter",reporter,"observedAt",Utc(when));}
  private static void Choice(Dictionary<string,object> state,DateTime now,string animation,string label){Need(new VioletAnimationSelector().Select(state,now,0,false).Animation==animation,label);}
  private static void PlaybackClockChecks(DateTime now){
   var state=State(now);
   var selector=new VioletAnimationSelector();
   var call=D("id","call-a","phase","request_pending","role","analysis","origin","assistant","phaseAt",Utc(now));
   Ai(state,now,new object[0],new[]{call});
   var first=selector.Select(state,now,10,false);
   Need(first.Animation=="new_thinking"&&first.Tick(9)==0&&first.Tick(10)==0,"New playback starts on the first pose");
   foreach(double elapsed in new[]{0.012,0.0341,0.0649,0.101}){
    Need(Math.Abs(first.Tick(10+elapsed)-elapsed*30)<1e-10,"Irregular render time preserves fractional ticks at "+elapsed.ToString(CultureInfo.InvariantCulture)+" seconds");
   }
   call["id"]="call-b";
   var handoff=selector.Select(state,now,10.5,false);
   Need(handoff.Animation==first.Animation&&handoff.Source=="assistant:call-b"&&handoff.Started==first.Started,
        "Another inference call can take over the same animation without rewinding");
   call["role"]="reviewer";
   var review=selector.Select(state,now,11,false);
   Need(review.Animation=="new_reviewing"&&review.Tick(11)==0,"Changing from thinking to reviewing starts the new animation");
   Voice(state,now,"browser_tts","speaking");
   var browserVoice=selector.Select(state,now,12,false);
   Voice(state,now,"windows_sapi","speaking");
   var windowsVoice=selector.Select(state,now,12.5,false);
   Need(browserVoice.Animation=="new_speaking"&&windowsVoice.Animation==browserVoice.Animation&&
        windowsVoice.Source!=browserVoice.Source&&windowsVoice.Tick(12.5)==0,"A different voice playback source begins its own speaking loop");
  }
  private static void PoseCurveChecks(){
   const double step=0.00001;
   // The circular order is 2, 5, 7, 1. The 5 and 2 keys are both on rising slopes.
   double slopeBefore=(5-VioletAnimationAssets.InterpolatePose(1,2,5,7,1-step))/step;
   double slopeAfter=(VioletAnimationAssets.InterpolatePose(2,5,7,1,step)-5)/step;
   Need(slopeBefore>0.1&&Math.Abs(slopeBefore-slopeAfter)<0.001,"A moving pose retains continuous velocity through an interior key");
   slopeBefore=(2-VioletAnimationAssets.InterpolatePose(7,1,2,5,1-step))/step;
   slopeAfter=(VioletAnimationAssets.InterpolatePose(1,2,5,7,step)-2)/step;
   Need(slopeBefore>0.1&&Math.Abs(slopeBefore-slopeAfter)<0.001,"The curve joins the final and first segments of a moving loop smoothly");

   foreach(double[] keys in new[]{new[]{-18.0,2.0,3.0,100.0},new[]{12.0,11.0,1.0,3.0},new[]{4.0,3.0,3.0,9.0}}){
    Need(VioletAnimationAssets.InterpolatePose(keys[0],keys[1],keys[2],keys[3],0)==keys[1]&&
         VioletAnimationAssets.InterpolatePose(keys[0],keys[1],keys[2],keys[3],1)==keys[2],"The pose lands exactly on its authored keys");
    double last=keys[1];
    for(int sample=1;sample<=100;sample++){
     double value=VioletAnimationAssets.InterpolatePose(keys[0],keys[1],keys[2],keys[3],sample/100.0);
     if(!(value>=Math.Min(keys[1],keys[2])&&value<=Math.Max(keys[1],keys[2])&&(value-last)*(keys[2]-keys[1])>=0))
      throw new Exception("Pose overshot or reversed between neighboring keys");
     last=value;
    }
   }
   checks.Add("Rising, falling and held segments stay inside their authored motion range");
  }
  private static byte[] RenderPose(VioletAnimationAssets assets,string id,double tick){
   using(var bitmap=new Bitmap(192,208))
   using(var graphics=Graphics.FromImage(bitmap))
   using(var encoded=new MemoryStream()){
    graphics.Clear(Color.Black);
    assets.Draw(graphics,id,tick,new Rectangle(0,0,bitmap.Width,bitmap.Height));
    bitmap.Save(encoded,ImageFormat.Png);
    return encoded.ToArray();
   }
  }
  private static void RenderTimingChecks(VioletAnimationAssets assets){
   const string loop="new_thinking",oneShot="new_success";
   int loopLength=assets.FrameCount(loop);
   Need(assets.FrameIndex(loop,loopLength+0.75)==0.75,"Fractional playback wraps at the exact sequence duration");
   var sample=RenderPose(assets,loop,2.875);
   Need(!System.Linq.Enumerable.SequenceEqual(sample,RenderPose(assets,loop,2.125)),"The renderer moves between two samples inside one 30 Hz tick");
   Need(System.Linq.Enumerable.SequenceEqual(sample,RenderPose(assets,loop,loopLength+2.875)),"A wrapped loop renders the same fractional pose as its first cycle");
   int oneShotLength=assets.FrameCount(oneShot);
   int lastKey=oneShotLength-VioletAnimationAssets.Specifications[oneShot][1];
   var hold=RenderPose(assets,oneShot,lastKey);
   Need(System.Linq.Enumerable.SequenceEqual(hold,RenderPose(assets,oneShot,lastKey+0.75))&&
        System.Linq.Enumerable.SequenceEqual(hold,RenderPose(assets,oneShot,oneShotLength*3.0)),"A one-shot holds its exact final artwork through the remaining interval and after playback");
  }
  private static void LiveContracts(DateTime now){
   foreach(string channel in new[]{"microphone_capture","browser_tts","windows_sapi"}){var state=State(now);Voice(state,now,channel,channel=="microphone_capture"?"listening":"speaking");Choice(state,now,channel=="microphone_capture"?"new_listening":"new_speaking","Actual fresh voice source selects animation: "+channel);var summary=Values.Obj(Values.Obj(state["coolerDisplay"])["voiceActivity"]);var row=Values.Rows(summary["sources"])[0];row["phase"]=channel=="microphone_capture"?"speaking":"listening";Choice(state,now,"new_resting","Voice source cannot claim the opposite phase: "+channel);}
   foreach(string field in new[]{"origin","source","phase"}){var state=State(now);Voice(state,now);Values.Rows(Values.Obj(Values.Obj(state["coolerDisplay"])["voiceActivity"])["sources"])[0][field]="unverified";Choice(state,now,"new_resting","Unknown voice identity rejected: "+field);}
   foreach(string level in new[]{"summary","row"})foreach(double age in new[]{-0.001,4.999,5.0,5.001}){var state=State(now);Voice(state,now);var summary=Values.Obj(Values.Obj(state["coolerDisplay"])["voiceActivity"]);var target=level=="summary"?summary:Values.Rows(summary["sources"])[0];target["observedAt"]=Utc(now.AddSeconds(-age));Choice(state,now,age>=0&&age<5?"new_listening":"new_resting","Voice "+level+" strict five-second freshness: "+age.ToString(CultureInfo.InvariantCulture));}
   {
    var state=State(now);Voice(state,now);var summary=Values.Obj(Values.Obj(state["coolerDisplay"])["voiceActivity"]);summary["available"]=false;Choice(state,now,"new_resting","Unavailable voice summary cannot animate");summary["available"]="true";Choice(state,now,"new_resting","Voice availability must be an actual boolean");summary["available"]=true;summary["sources"]=new object[0];Choice(state,now,"new_resting","Empty full-state voice update stops animation");
    state=State(now);state["microphoneArmed"]=true;state["attachments"]=new[]{D("type","audio")};state["voicePreferences"]=D("speak",true);Ai(state,now,new object[0],new[]{D("id","audio-inference","phase","request_pending","phaseAt",Utc(now),"role","analysis","origin","assistant_ui")});Choice(state,now,"new_thinking","Audio attachment, armed permission and speech preference do not imply live voice");
    state=State(now);Voice(state,now);var selector=new VioletAnimationSelector();var first=selector.Select(state,now,10,false);state["utc"]=Utc(now.AddSeconds(1));Voice(state,now.AddSeconds(1));Need(selector.Select(state,now.AddSeconds(1),11,false).Started==first.Started,"Voice heartbeat preserves animation phase");Values.Obj(state["coolerDisplay"])["voiceActivity"]=D("available",true,"observedAt",Utc(now.AddSeconds(1)),"sources",new object[0]);Need(selector.Select(state,now.AddSeconds(1),11.1,false).Animation=="new_resting","Explicit voice stop clears immediately");Voice(state,now.AddSeconds(1));Need(selector.Select(state,now.AddSeconds(1),11.2,false).Started==11.2,"Restarted voice source begins a new loop");Choice(state,now.AddSeconds(1),"new_listening","Selector restart may resume evidenced ongoing capture");state["utc"]=Utc(now.AddSeconds(-15));Choice(state,now,"legacy_neutral","Stale whole snapshot suppresses otherwise fresh voice");
   }
   foreach(string reporter in new[]{"dot","local_task","demo","unverified",""}){var state=State(now);Interrupted(state,now,reporter);Choice(state,now,reporter=="dot"||reporter=="local_task"?"new_concerned":"new_resting","Only verified interrupted Violet reports select concern: "+reporter);}
   {var state=State(now);Interrupted(state,now);var report=Values.Obj(state["violet"]);report.Remove("activity");report["status"]="interrupted";Choice(state,now,"new_resting","Generic interrupted status cannot substitute for explicit Violet activity");Interrupted(state,now);state["utc"]=Utc(now.AddSeconds(-15));Choice(state,now,"legacy_neutral","Stale snapshot suppresses otherwise fresh Violet interruption");}
   {
    var state=State(now);Interrupted(state,now);state["demo"]=true;Choice(state,now,"new_resting","Demo snapshot cannot claim live concern");state.Remove("demo");var report=Values.Obj(state["violet"]);report["connected"]=false;Choice(state,now,"new_resting","Disconnected Violet report cannot claim concern");report["connected"]=true;report["stale"]=true;Choice(state,now,"new_resting","Explicit stale Violet report cannot claim concern");report.Remove("stale");Choice(state,now,"new_resting","Unknown Violet freshness cannot claim concern");report["stale"]=false;report["observedAt"]=Utc(now.AddSeconds(-180));Choice(state,now,"new_resting","Expired Violet observation cannot claim concern");report["observedAt"]=Utc(now.AddMilliseconds(1));Choice(state,now,"new_resting","Future Violet observation cannot claim concern");report["observedAt"]=Utc(now);report["activity"]="idle";Choice(state,now,"new_resting","Explicit Violet source clearance stops concern");report["activity"]="queued";Choice(state,now,"new_resting","Queued Violet work does not imply concern");
   }
   {
    var state=State(now);Connection(state,now);Choice(state,now,"new_reconnecting","Established recovery private contract selects reconnecting despite transient error and connecting worker phase");Values.Obj(state["display"])["requestId"]=8;Choice(state,now,"new_resting","Late recovery request cannot animate a newer attempt");
    foreach(object bad in new object[]{true,"7",7.0,-7,ulong.MaxValue}){state=State(now);Connection(state,now,bad);Choice(state,now,"new_resting","Recovery request identity rejects nonintegral or invalid values: "+bad.ToString());}
    foreach(object valid in new object[]{(byte)7,(short)7,7,(uint)7,(long)7,(ulong)7}){state=State(now);Connection(state,now,valid);Choice(state,now,"new_reconnecting","Integral recovery identity accepted: "+valid.GetType().Name);}
    foreach(string field in new[]{"source","phase"}){state=State(now);Connection(state,now);Values.Obj(Values.Obj(state["coolerDisplay"])["connectionActivity"])[field]="unverified";Choice(state,now,"new_resting","Invalid recovery observation rejected: "+field);}
    foreach(double age in new[]{-0.001,4.999,5.0,5.001}){state=State(now);Connection(state,now.AddSeconds(-age));Choice(state,now,age>=0&&age<5?"new_reconnecting":"new_resting","Recovery strict five-second freshness: "+age.ToString(CultureInfo.InvariantCulture));}
    foreach(object desired in new object[]{false,"true",1}){state=State(now);Connection(state,now);Values.Obj(state["display"])["desiredConnected"]=desired;Choice(state,now,"new_resting","Recovery requires actual current connect intent: "+desired.ToString());}
    foreach(string code in new[]{"writer_conflict","map_ownership_conflict","ownership_conflict","cleanup_failed","configuration_changed","recovery_exhausted","invalid_pins","invalid_configuration","permission_denied"}){state=State(now);Connection(state,now);Values.Obj(state["display"])["errorCode"]=code;Choice(state,now,"new_resting","Terminal recovery error cannot animate retries: "+code);}
    state=State(now);Connection(state,now);var selector=new VioletAnimationSelector();var first=selector.Select(state,now,20,false);Connection(state,now,(long)8);var next=selector.Select(state,now,20.1,false);Need(next.Animation=="new_reconnecting"&&next.Source!=first.Source&&next.Started==20.1,"New recovery request resets its own loop");Values.Obj(state["coolerDisplay"]).Remove("connectionActivity");Values.Obj(state["display"])["connected"]=true;Need(selector.Select(state,now,20.2,false).Animation=="new_resting","ACK clears private recovery observation immediately");Values.Obj(state["display"])["status"]="reconnecting";Choice(state,now,"new_resting","Public reconnecting label alone is not established-recovery evidence");Connection(state,now);state["utc"]=Utc(now.AddSeconds(-15));Choice(state,now,"legacy_neutral","Stale snapshot suppresses a fresh private recovery observation");
   }
   {
    var state=State(now);Voice(state,now,"browser_tts","speaking");var summary=Values.Obj(Values.Obj(state["coolerDisplay"])["voiceActivity"]);summary["sources"]=new[]{D("origin","assistant_ui","source","browser_tts","phase","speaking","observedAt",Utc(now)),D("origin","assistant_ui","source","microphone_capture","phase","listening","observedAt",Utc(now))};Ai(state,now,new[]{D("id","review","phase","reviewing","origin","buddy","observedAt",Utc(now))},new object[0]);Choice(state,now,"new_listening","Listening outranks speaking and reviewing");Connection(state,now);Choice(state,now,"new_reconnecting","Established recovery outranks voice");Interrupted(state,now);Choice(state,now,"new_concerned","Verified interruption outranks recovery");Graph(state,now,"needs_input");Choice(state,now,"legacy_waiting","Needs input outranks interruption and recovery");Ai(state,now,new[]{D("id","failure","phase","failed","origin","buddy","observedAt",Utc(now))},new object[0]);Choice(state,now,"legacy_failure","Failure outranks all new live states");
   }
   foreach(string live in new[]{"listening","speaking","concerned","reconnecting"}){
    var selector=new VioletAnimationSelector();var state=State(now);selector.Select(state,now,0,false);var terminal=now.AddSeconds(1);state=State(terminal);Graph(state,terminal,"turn_finished");Need(selector.Select(state,terminal,1,false).Animation=="new_finished","Completion fixture starts before "+live);if(live=="concerned")Interrupted(state,terminal);else if(live=="reconnecting")Connection(state,terminal);else Voice(state,terminal,live=="listening"?"microphone_capture":"windows_sapi",live);Need(selector.Select(state,terminal,1.1,false).Animation=="new_"+live,"Live state preempts completion: "+live);state.Remove("violet");Values.Obj(state["coolerDisplay"]).Remove("voiceActivity");Values.Obj(state["coolerDisplay"]).Remove("connectionActivity");Need(selector.Select(state,terminal,1.2,false).Animation=="new_resting","Completion cannot resume after live state stops: "+live);
    state=State(terminal);Graph(state,terminal,"turn_finished");if(live=="concerned")Interrupted(state,terminal);else if(live=="reconnecting")Connection(state,terminal);else Voice(state,terminal,live=="listening"?"microphone_capture":"windows_sapi",live);selector.Select(state,terminal,1.3,false);Need(new VioletAnimationSelector().Select(state,terminal,0,false).Animation=="new_"+live,"Selector restart resumes evidenced state without cached terminal reaction: "+live);
   }
   var reached=new HashSet<string>();Action<Dictionary<string,object>,string> reach=delegate(Dictionary<string,object> observed,string expected){var selected=new VioletAnimationSelector().Select(observed,now,0,false).Animation;Need(selected==expected,"Automatic evidenced reachability: "+expected);reached.Add(selected);};
   {var state=State(now);reach(state,"new_resting");Values.Obj(state["coolerDisplay"])["activityPartial"]=true;reach(state,"legacy_neutral");state=State(now);Graph(state,now,"working");reach(state,"legacy_working");Graph(state,now,"needs_input");reach(state,"legacy_waiting");Ai(state,now,new[]{D("id","f","phase","failed","observedAt",Utc(now))},new object[0]);reach(state,"legacy_failure");state=State(now);Ai(state,now,new object[0],new[]{D("id","c","role","analysis","phase","request_pending","phaseAt",Utc(now))});reach(state,"new_thinking");Ai(state,now,new object[0],new[]{D("id","c","role","reviewer","phase","request_pending","phaseAt",Utc(now))});reach(state,"new_reviewing");state=State(now);Voice(state,now);reach(state,"new_listening");Voice(state,now,"windows_sapi","speaking");reach(state,"new_speaking");state=State(now);Interrupted(state,now);reach(state,"new_concerned");state=State(now);Connection(state,now);reach(state,"new_reconnecting");
    var selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);var terminal=now.AddSeconds(1);state=State(terminal);Graph(state,terminal,"turn_finished");reached.Add(selector.Select(state,terminal,1,false).Animation);selector=new VioletAnimationSelector();selector.Select(State(now),now,0,false);reached.Add(selector.Select(State(now),now,.1,true).Animation);
    selector=new VioletAnimationSelector();state=State(now);state["projects"]=new[]{D("id","verified-project","health",D("status","unknown"))};selector.Select(state,now,0,false);state=State(terminal);state["projects"]=new[]{D("id","verified-project","health",D("status","passed","current",true,"source","test_receipt","observedAt",Utc(terminal),"baseline",D("clean",true,"head",new string('a',40))))};var success=selector.Select(state,terminal,1,false);Need(success.Animation=="new_success","Current clean verified test receipt reaches success after project baseline");reached.Add(success.Animation);Values.Obj(Values.Rows(state["projects"])[0]["health"])["current"]=false;Need(selector.Select(state,terminal,1.1,false).Animation=="new_resting","Lost current test baseline clears success reaction");
   }
   Need(reached.SetEquals(VioletAnimationAssets.Specifications.Keys),"All fourteen reviewed animations are automatically reachable from evidenced snapshot fixtures");
  }
  private static byte[] Resource(){using(var stream=typeof(VioletAnimationAssets).Assembly.GetManifestResourceStream(VioletAnimationAssets.ResourceName))using(var output=new MemoryStream()){if(stream==null)throw new Exception("Test resource absent");stream.CopyTo(output);return output.ToArray();}}
  private static bool Refuses(byte[] value){try{using(var s=new MemoryStream(value,false))using(var assets=VioletAnimationAssets.Load(s))return false;}catch(InvalidDataException){return true;}catch(EndOfStreamException){return true;}}
  [STAThread]private static int Main(string[] args){try{
   if(args.Length!=1)throw new ArgumentException("Isolated output directory required.");string output=Path.GetFullPath(args[0]);if(Directory.Exists(output))throw new IOException("Preserve previous checks; use absent output.");Directory.CreateDirectory(output);
   PoseCurveChecks();
   var watch=Stopwatch.StartNew();byte[] data=Resource();using(var stream=new MemoryStream(data,false))using(var assets=VioletAnimationAssets.Load(stream)){
    watch.Stop();double loadMs=watch.Elapsed.TotalMilliseconds;Need(assets.Count==14,"Exactly fourteen embedded animations load");int frames=0;var steady=Stopwatch.StartNew();
    foreach(var pair in VioletAnimationAssets.Specifications){string id=pair.Key;int count=pair.Value[0];Need(assets.FrameCount(id)==count,"Reviewed frame count: "+id);Need(assets.FrameIndex(id,-1)==0,"Negative playback clamps: "+id);Need(assets.FrameIndex(id,count-1)==count-1,"Last frame retained: "+id);Need(assets.FrameIndex(id,count)==(pair.Value[2]==1?count-1:0),"Exact wrap or one-shot hold: "+id);Need(assets.FrameIndex(id,count*4+3)==(pair.Value[2]==1?count-1:3),"Repeated duration playback: "+id);
     for(int tick=0;tick<count;tick++)using(var black=new Bitmap(480,480))using(var bright=new Bitmap(480,480))using(var a=Graphics.FromImage(black))using(var b=Graphics.FromImage(bright)){
      a.Clear(Color.Black);b.Clear(Color.Black);b.FillRectangle(Brushes.Lime,233,281,15,15);assets.Draw(a,id,tick,new Rectangle(166,187,148,160));assets.Draw(b,id,tick,new Rectangle(166,187,148,160));for(int y=282;y<=294;y++)for(int x=234;x<=246;x++)if(black.GetPixel(x,y)!=bright.GetPixel(x,y))throw new Exception("Hidden endpoint leaked: "+id+"/"+tick);frames++;
     }
    }steady.Stop();Need(frames==678,"All 678 native frames occlude the hidden endpoint");
    RenderTimingChecks(assets);
    File.WriteAllText(Path.Combine(output,"timing.json"),new JavaScriptSerializer().Serialize(D("assetLoadMs",loadMs,"nativeDrawCount",frames*2,"totalDrawMs",steady.Elapsed.TotalMilliseconds,"averageDrawMs",steady.Elapsed.TotalMilliseconds/(frames*2),"hardwareAccessed",false)));
   }
   var corrupt=(byte[])data.Clone();corrupt[0]^=1;Need(Refuses(corrupt),"Invalid resource magic rejected");corrupt=(byte[])data.Clone();corrupt[5]=255;corrupt[6]=255;corrupt[7]=255;corrupt[8]=127;Need(Refuses(corrupt),"Oversized metadata refused before decoding");var extra=new byte[data.Length+1];Buffer.BlockCopy(data,0,extra,0,data.Length);Need(Refuses(extra),"Trailing resource bytes rejected");var shortData=new byte[data.Length-1];Buffer.BlockCopy(data,0,shortData,0,shortData.Length);Need(Refuses(shortData),"Truncated resource rejected");corrupt=(byte[])data.Clone();corrupt[corrupt.Length-30]^=1;Need(Refuses(corrupt),"Corrupt PNG hash rejected before GDI decode");
   DateTime now=DateTime.UtcNow;var state=State(now);var selector=new VioletAnimationSelector();Need(selector.Select(state,now,0,false).Animation=="new_resting","Verified empty activity may rest");Values.Obj(state["coolerDisplay"])["activityPartial"]=true;Need(selector.Select(state,now,1,false).Animation=="legacy_neutral","Partial coverage cannot claim idle");state=State(now);
   Ai(state,now,new[]{D("id","queued","phase","queued","origin","assistant","observedAt",Utc(now))},new object[0]);Need(selector.Select(state,now,2,false).Animation=="legacy_neutral","Queued work does not imply thinking");
   state["projects"]=new[]{D("id","p","workspace",D("source","INTERLINKED AI coordinator","status","working","observedAt",Utc(now)))};Need(selector.Select(state,now,2.1,false).Animation=="legacy_neutral","Coordinator workspace does not promote queued AI to working");state["projects"]=new object[0];
   Ai(state,now,new[]{D("id","long","phase","request_pending","origin","assistant","observedAt",Utc(now),"phaseAt",Utc(now.AddMinutes(-4)))},new[]{D("id","long-call","flowId","long","phase","request_pending","role","analysis","phaseAt",Utc(now.AddMinutes(-4)))});Need(selector.Select(state,now,2.2,false).Animation=="new_thinking","Owned long-running request retains thinking with fresh parent heartbeat");
   Ai(state,now,new object[0],new[]{D("id","call","phase","request_pending","role","analysis","origin","assistant","phaseAt",Utc(now))});Need(selector.Select(state,now,3,false).Animation=="new_thinking","Observed sent inference selects thinking");
   Ai(state,now,new object[0],new[]{D("id","call","phase","request_pending","role","reviewer","origin","assistant","phaseAt",Utc(now))});Need(selector.Select(state,now,4,false).Animation=="new_reviewing","Observed reviewer call selects reviewing");
   Ai(state,now,new[]{D("id","flow","phase","result_ready","resultState","review_required","origin","buddy","observedAt",Utc(now))},new object[0]);Need(selector.Select(state,now,5,false).Animation=="legacy_waiting","Review-required result is input, not finished or success");
   Ai(state,now,new[]{D("id","flow","phase","failed","origin","buddy","observedAt",Utc(now))},new object[0]);Need(selector.Select(state,now,6,false).Animation=="legacy_failure","Fresh failure outranks activity");state["utc"]=Utc(now.AddSeconds(-16));Need(selector.Select(state,now,7,false).Animation=="legacy_neutral","Stale whole snapshot stops reaction");
   selector=new VioletAnimationSelector();state=State(now);Graph(state,now,"turn_finished");Need(selector.Select(state,now,0,false).Animation=="new_resting","Terminal event present at bootstrap is consumed");
   selector=new VioletAnimationSelector();selector.Select(D(),now,0,false);state=State(now.AddMilliseconds(100));Graph(state,now,"turn_finished");Need(selector.Select(state,now.AddMilliseconds(100),.1,false).Animation=="new_resting","Initial empty worker render cannot enable replay of cached completion");
   selector=new VioletAnimationSelector();state=State(now);state["lifecycleGraph"]=D("available",false,"nodes",new object[0]);Values.Obj(state["ai"])["available"]=false;selector.Select(state,now,0,false);state=State(now.AddMilliseconds(100));Graph(state,now,"turn_finished");Ai(state,now.AddMilliseconds(100),new[]{D("id","cached","phase","completed","terminalAt",Utc(now),"observedAt",Utc(now.AddMilliseconds(100)),"origin","buddy")},new object[0]);Need(selector.Select(state,now.AddMilliseconds(100),.1,false).Animation=="new_resting","Late source bootstrap consumes already terminal AI and Codex observations");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);DateTime terminal=now.AddSeconds(1);state=State(terminal);Graph(state,terminal,"turn_finished");Need(selector.Select(state,terminal,1,false).Animation=="new_finished","New confirmed Codex completion selects finished");state["utc"]=Utc(terminal.AddSeconds(2.999));Need(selector.Select(state,terminal.AddSeconds(2.999),3.999,false).Animation=="new_finished","Completion remains before exact three-second limit");state["utc"]=Utc(terminal.AddSeconds(3));Need(selector.Select(state,terminal.AddSeconds(3),4,false).Animation=="new_resting","Completion expires at exact three seconds");state["utc"]=Utc(terminal.AddSeconds(3.1));Need(selector.Select(state,terminal.AddSeconds(3.1),4.1,false).Animation=="new_resting","Repeated result reads cannot replay completion");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);state=State(terminal);Graph(state,terminal,"turn_finished");selector.Select(state,terminal,1,false);Ai(state,terminal,new[]{D("id","fail","phase","failed","observedAt",Utc(terminal))},new object[0]);Need(selector.Select(state,terminal,1.1,false).Animation=="legacy_failure","Failure preempts completion");Ai(state,terminal,new object[0],new object[0]);Need(selector.Select(state,terminal,1.2,false).Animation=="new_resting","Preempted completion cannot resume");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);state=State(terminal);Graph(state,terminal,"turn_finished");selector.Select(state,terminal,1,false);Values.Rows(Values.Obj(state["lifecycleGraph"])["nodes"])[0]["confidence"]="stale";Need(selector.Select(state,terminal,1.1,false).Animation=="new_resting","Explicit stale terminal preempts its active reaction");Values.Rows(Values.Obj(state["lifecycleGraph"])["nodes"])[0]["confidence"]="observed";Need(selector.Select(state,terminal,1.2,false).Animation=="new_resting","Cleared staleness cannot resurrect the same terminal");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);state=State(terminal);Graph(state,terminal,"turn_finished");selector.Select(state,terminal,1,false);state["lifecycleGraph"]=D("available",false,"nodes",new object[0]);Values.Obj(state["coolerDisplay"])["activityAvailable"]=false;Need(selector.Select(state,terminal,1.1,false).Animation=="legacy_neutral","Unavailable graph cancels Codex reaction and cannot claim idle");
   selector=new VioletAnimationSelector();state=State(now);state["violet"]=D("connected",true,"stale",false,"activity","working","observedAt",Utc(now),"reporter","local_task");selector.Select(state,now,0,false);state["utc"]=Utc(now.AddSeconds(-16));selector.Select(state,now,.1,false);state["utc"]=Utc(now);Values.Obj(state["violet"])["activity"]="turn_finished";Need(selector.Select(state,now,.2,false).Animation=="new_resting","Coverage gap clears conservative Violet working-to-finished latch");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);Need(selector.Select(state,now,.1,true).Animation=="new_greeting","First acknowledged stream may greet");Need(selector.Select(state,now.AddSeconds(3),3.1,true).Animation=="new_resting","Established stream cannot replay greeting");
   selector=new VioletAnimationSelector();state=State(now);selector.Select(state,now,0,false);for(int i=0;i<300;i++){var t=now.AddMilliseconds(i+1);state=State(t);Graph(state,t,"turn_finished","task-"+i);selector.Select(state,t,(i+1)/1000.0,false);}Need(selector.ConsumedCount<=256,"Terminal identity memory remains bounded");
   var old=now.AddMilliseconds(1);state=State(now.AddSeconds(1));Graph(state,old,"turn_finished","task-0");var after=selector.Select(state,now.AddSeconds(1),1,false);Need(after.Source.IndexOf("task-0",StringComparison.Ordinal)<0,"Overflow watermark suppresses evicted terminal replay");
   PlaybackClockChecks(now);LiveContracts(now);
   File.WriteAllText(Path.Combine(output,"report.json"),new JavaScriptSerializer().Serialize(D("format","interlinked-violet-animation-tests-v1","status","PASS","checks",checks,"hardwareAccessed",false,"installedFilesChanged",false)));
   Console.WriteLine("VIOLET_ANIMATION_CHECKS_PASS "+checks.Count);return 0;
  }catch(Exception ex){Console.Error.WriteLine(ex.ToString());return 1;}}
 }
}
