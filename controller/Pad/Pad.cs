using System;
using System.IO;
using System.Globalization;
using System.Collections.Generic;
using System.Linq;

using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.SceneManagement;
using Newtonsoft.Json;
using InControl;
using IC = InControl.InputControlType;
using IM = InControl.InputManager;

// Ordinary InControl device. No patches to player actions, physics, saves or stats.
public sealed class LocalPad : InputDevice {
    public string keys = "";
    public static readonly Dictionary<IC,string> Map = new Dictionary<IC,string>{
        {IC.DPadLeft,"l"},{IC.DPadRight,"r"},{IC.DPadUp,"u"},{IC.DPadDown,"d"},
        {IC.Action1,"jz"},{IC.Action2,"bx"},{IC.Action3,"a"},{IC.Action4,"n"},
        {IC.LeftTrigger,"s"},{IC.RightTrigger,"c"},{IC.LeftBumper,"m"},{IC.RightBumper,"f"},
        {IC.Back,"i"},{IC.Start,"p"}
    };
    public LocalPad() : base("Local virtual gamepad") {
        DeviceClass=InputDeviceClass.Controller;
        DeviceStyle=InputDeviceStyle.Xbox360;
        foreach (var item in Map) AddControl(item.Key,item.Key.ToString());
    }
    public override void Update(ulong tick,float dt) {
        foreach (var b in Map) {
            bool down=false;
            foreach (char k in b.Value) if(keys.IndexOf(k)>=0) {down=true;break;}
            UpdateWithState(b.Key,down,tick,dt);
        }
    }
}


public class KnightPad : MonoBehaviour {
    static readonly string Root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"HKRunDesk","live");
    static readonly string Arm=Path.Combine(Root,"session.on"), Request=Path.Combine(Root,"control.txt");
    static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
    LocalPad pad;
    readonly Queue<string> queue=new Queue<string>();
    bool armed,attached,priorRun,priorSuspend,grab,needGround;
    long limit;
    string id="",stage="",condition="",sceneStart="",status="boot";
    float readAt, nextState, nextLife, until, began, activeTo, logAt;
    int version;
    static void Put(string name,string text) {
        string p=Path.Combine(Root,name), t=p+".tmp";
        File.WriteAllText(t,text);
        if(File.Exists(p))File.Replace(t,p,null);else File.Move(t,p);
    }
    void Awake() {
        if(!File.Exists(Arm) || DateTime.UtcNow-File.GetLastWriteTimeUtc(Arm)>TimeSpan.FromMinutes(8)) return;
        if(!long.TryParse(File.ReadAllText(Arm).Trim(),out limit) || DateTimeOffset.UtcNow.ToUnixTimeSeconds()>=limit)return;
        armed=true;priorRun=Application.runInBackground;Application.runInBackground=true;
        Put("started.txt",DateTime.UtcNow.ToString("O")+" "+Application.version);
        UnityEngine.Debug.Log("Input and observations active. Press F12 to disconnect.");
    }
    void Off(){
        if(!armed)return;
        armed=false; queue.Clear();
        if(pad!=null){pad.keys=""; if(pad.IsAttached) IM.DetachDevice(pad);}
        if(attached)IM.SuspendInBackground=priorSuspend;
        Application.runInBackground=priorRun;
        Put("off.txt",DateTime.UtcNow.ToString("O"));
    }
    void OnDestroy(){ Off(); }
    static bool IsDown(char k,string s)=>s.IndexOf(k)>=0;
    void SetKeys(string s) {pad.keys=s;}
    void Read(float now){
        if(!File.Exists(Request))return;
        var stamp=File.GetLastWriteTimeUtc(Request);
        string input=File.ReadAllText(Request).Trim();File.Delete(Request);
        if(DateTime.UtcNow-stamp>TimeSpan.FromSeconds(3))return;
        string[] pair=input.Split('|');
        if(pair.Length!=2 || pair[0].Length>30 || pair[0]==id)return;
        string[] words=pair[1].Split(new[]{' '},StringSplitOptions.RemoveEmptyEntries);
        if(words.Length>256)return;
        id=pair[0];status="playing";stage=condition="";queue.Clear();
        foreach(string w in words)queue.Enqueue(w);
        until=now;activeTo=now+1;sceneStart=UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
        nextState=0;
    }
    bool Reached(string scene) {
        if(condition=="")return false;
        if(condition=="room")return scene!=sceneStart && scene!="";
        var h=HeroController.UnsafeInstance;
        if(!h || h.cState==null)return false;
        if(condition=="land")return h.cState.onGround && Time.realtimeSinceStartup-began>.055f;
        if(condition=="move")return h.acceptingInput && h.cState.onGround;
        if(condition=="stop")return !h.acceptingInput;
        if(condition=="wall")return h.cState.touchingWall;
        if(condition=="entry")return scene!=sceneStart && h.acceptingInput && h.cState.onGround;
        if(condition.Length<3)return false;
        var v=h.transform.position;
        float a=condition[0]=='x'?v.x:v.y;
        float b=float.Parse(condition.Substring(2),Inv);
        return condition[1]=='>'?a>=b:a<=b;
    }
    void Next(float now,string scene){
        while(queue.Count>0){
            string w=queue.Dequeue();
            if(w=="photo"){grab=true;continue;}
            if(w=="terrain"){needGround=true;continue;}
            if(w=="end"){Off();return;}
            if(w=="room"){sceneStart=scene;continue;}
            var parts=w.Split(':');
            string keys=parts[0].Replace("-","");
            if(parts.Length<2 || keys.Any(k=>"lrudjzbxanscmfip".IndexOf(k)<0) ||
               (IsDown('l',keys)&&IsDown('r',keys)) || (IsDown('u',keys)&&IsDown('d',keys)))throw new FormatException();
            int ms=int.Parse(parts[1],Inv);
            if(ms<1||ms>15000)throw new FormatException();
            condition=parts.Length>2?parts[2]:"";
            stage=w;began=now;until=now+ms*.001f;SetKeys(keys);
            nextState=0;return;
        }
        stage=condition="";SetKeys("");status="done";nextState=0;
    }
    void Update(){
        if(!armed)return;
        float now=Time.realtimeSinceStartup;
        try {
            if(now>=nextLife){
                nextLife=now+.1f;
                if(DateTimeOffset.UtcNow.ToUnixTimeSeconds()>=limit || !File.Exists(Arm)){Off();return;}
            }
            if(Application.isFocused && Input.GetKeyDown(KeyCode.F12)){Off();return;}
            if(!IM.IsSetup)return;
            if(pad==null || !pad.IsAttached){
                if(!attached)priorSuspend=IM.SuspendInBackground;
                pad=new LocalPad();IM.AttachDevice(pad);attached=true;status="ready";
            }
            if(IM.SuspendInBackground)IM.SuspendInBackground=false;
            if(now>=readAt){readAt=now+.008f;Read(now);}
            if(status=="playing"){
                string scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
                if(now>=until || Reached(scene))Next(now,scene);
                activeTo=now+.6f;
            }
        }catch(Exception ex){
            if(pad!=null)pad.keys="";stage=condition="";status="error";queue.Clear();
            if(now>logAt){UnityEngine.Debug.LogError(ex);logAt=now+3f;}
        }
    }
    static double R(float value)=>Math.Round(value,3);
    object Observe(float now) {
        var g=GameManager.UnsafeInstance;
        var h=HeroController.UnsafeInstance;
        var p=g?g.playerData:null;
        var st=h?h.cState:null;
        var pos=h?h.transform.position:Vector3.zero;
        var rb=h?h.GetComponent<Rigidbody2D>():null;
        var v=rb?rb.linearVelocity:Vector2.zero;
        var ui=EventSystem.current?EventSystem.current.currentSelectedGameObject:null;
        var scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene().name;
        object enemies=Array.Empty<object>();
        try{ if(h && st!=null && g && ((int)g.gameState==4 || (int)g.gameState==5)) enemies=Enemies.Scan(pos); }
        catch(Exception ex){if(now>logAt){UnityEngine.Debug.LogWarning(ex);logAt=now+5f;}}
        var cam=Camera.main;
        var cp=cam?cam.transform.position:Vector3.zero;
        return new {
            v=++version, t=DateTimeOffset.Now.ToString("o"), now=R(now), frame=Time.frameCount, dt=R(Time.unscaledDeltaTime),
            id,status,stage,keys=pad==null?"":pad.keys,left=queue.Count, attached=pad!=null&&pad.IsAttached,focused=Application.isFocused,
            scene,game=g?g.gameState.ToString():"",paused=g&&g.isPaused,ui=ui?ui.name:"",
            control=h&&h.acceptingInput, bench=p?.atBench, hp=p?.health, blue=p?.healthBlue,maxHp=p?.maxHealth,
            mp=p?.MPCharge,geo=p?.geo,mode=p?.permadeathMode, nail=p?.nailDamage, spells=p?.fireballLevel, dash=p?.hasDash, claw=p?.hasWalljump,
            x=R(pos.x),y=R(pos.y),vx=R(v.x),vy=R(v.y),ground=st?.onGround,face=st==null?0:st.facingRight?1:-1,
            attacking=st?.attacking,jumping=st?.jumping,wall=st?.touchingWall,dead=st?.dead,transition=st?.transitioning,
            camX=R(cp.x),camY=R(cp.y),zoom=cam?R(cam.orthographicSize):0, enemies
        };
    }
    void LateUpdate(){
        if(!armed)return;
        float now=Time.realtimeSinceStartup;
        try{
            if(grab){grab=false;StartCoroutine(Photo(id));}
            if(needGround){
                needGround=false;
#if HAVE_GROUND
                var h=HeroController.UnsafeInstance;
                if(h)Put("terrain.json",JsonConvert.SerializeObject(new{id,scene=UnityEngine.SceneManagement.SceneManager.GetActiveScene().name,map=Ground.Scan(h.transform.position)}));
#endif
            }
            if(now<nextState)return;
            nextState=now+(now<activeTo?.023f:.135f);
            Put("state.json",JsonConvert.SerializeObject(Observe(now)));
        }catch(IOException){}catch(Exception ex){if(now>logAt){UnityEngine.Debug.LogError(ex);logAt=now+3f;}}
    }
    System.Collections.IEnumerator Photo(string key){
        yield return new WaitForEndOfFrame();
        var tex=ScreenCapture.CaptureScreenshotAsTexture();
        if(!tex)yield break;
        try{
            var data=tex.EncodeToJPG(92);string outPath=Path.Combine(Root,"screen.jpg");
            File.WriteAllBytes(outPath,data);Put("screen.txt",key);
        }finally{UnityEngine.Object.Destroy(tex);}
    }
}
