using System;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;
namespace Doorstop {
    public static class Entrypoint {
        static readonly string directory=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"HKRunDesk","live");
        static void Log(string line){File.AppendAllText(Path.Combine(directory,"startup.log"),DateTime.UtcNow.ToString("O")+" "+line+"\n");}
        public static void Start(){
            if (!File.Exists(Path.Combine(directory,"session.on")))return;
            Log("Session started");
            AppDomain.CurrentDomain.AssemblyLoad+=Load;
        }
        static void Load(object sender,AssemblyLoadEventArgs args) {
            if(args.LoadedAssembly.GetName().Name!="Assembly-CSharp")return;
            AppDomain.CurrentDomain.AssemblyLoad-=Load;
            try{ Listen(); Log("Ready for scene loaded"); }
            catch(Exception e){Log(e.ToString());}
        }
        static void Listen(){UnityEngine.SceneManagement.SceneManager.sceneLoaded+=Install;}
        static void Install(Scene scene,LoadSceneMode mode){
            UnityEngine.SceneManagement.SceneManager.sceneLoaded-=Install;
            try{
                Log("First scene "+scene.name);
                var controller=new GameObject("LocalHK1Pad");
                UnityEngine.Object.DontDestroyOnLoad(controller);
                controller.AddComponent<KnightPad>();
                Log("Device host active");
            } catch(Exception e) {Log(e.ToString());}
        }
    }
}
