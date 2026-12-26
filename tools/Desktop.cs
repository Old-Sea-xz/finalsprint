using System;
using System.IO;
using System.Diagnostics;
using System.Reflection;
using System.Windows.Forms;
class Player {
 [STAThread] static void Main(string[] args) {
  AppDomain.CurrentDomain.AssemblyResolve+=delegate(object sender,ResolveEventArgs e){
   if(new AssemblyName(e.Name).Name!="QRCoder")return null;
   using(Stream s=Assembly.GetExecutingAssembly().GetManifestResourceStream("QRCoder"))
   using(var ms=new MemoryStream()){s.CopyTo(ms);return Assembly.Load(ms.ToArray());}
  };
  try {
   string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
   bool separate=args.Length==1 && args[0]=="--isolated";
   string folder=Path.Combine(local,"FinalSprint",separate?"Isolated":"Player");
   string profile=separate?Path.Combine(folder,"Edge"):null;
   Directory.CreateDirectory(folder);
   string html=Path.Combine(folder,"FinalSprint.html");
   Application.EnableVisualStyles();
   using(var singleton=new System.Threading.Mutex(false,"Local\\FinalSprintSync")){
    bool owner;
    try{owner=singleton.WaitOne(0);}catch(System.Threading.AbandonedMutexException){owner=true;}
    if(!owner){
     if(separate || !File.Exists(html))throw new InvalidOperationException("请先关闭已打开的期末速通同步窗口。");
     Launch(html,local,profile);return;
    }
    try{
     byte[] secret=new byte[24];using(var rng=System.Security.Cryptography.RandomNumberGenerator.Create())rng.GetBytes(secret);
     string code=Lan.HexText(secret);
     using(var host=new Lan(folder,code,System.Net.IPAddress.Loopback,true)){
      using(var sync=new SyncWindow(folder)){
      host.PairDesktop=sync.PairDesktop;
      string ips=String.Join(",",Array.ConvertAll(Lan.Interfaces(),ip=>"\""+ip+"\""));
      string source;
      using(var sr=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Player")))source=sr.ReadToEnd();
      try{
       File.WriteAllText(html,source.Replace("<body>","<body><script>window.finalSprintHost={ips:["+ips+"],code:'"+code+"'}</script>"));
       Launch(html,local,profile);
       Application.Run(sync);
      }finally{File.WriteAllText(html,source);}
      }
     }
    }finally{singleton.ReleaseMutex();}
   }
  } catch(Exception e) {MessageBox.Show(e.Message,"FinalSprint");}
 }
 static void Launch(string html,string local,string profile){
   string url=new Uri(html).AbsoluteUri;
   bool launched=false;
   foreach (string root in new[]{Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),local}) {
    string edge=Path.Combine(root,"Microsoft","Edge","Application","msedge.exe");
    if (File.Exists(edge)) {
     string options=profile==null?"":"--user-data-dir=\""+profile+"\" --no-first-run --no-default-browser-check ";
     Process.Start(edge,options+"--app=\""+url+"\"");
     launched=true;break;
    }
   }
   if(!launched && profile!=null)throw new InvalidOperationException("独立资料目录需要使用 Microsoft Edge。");
   if(!launched)Process.Start(new ProcessStartInfo(html){UseShellExecute=true});
 }
}
