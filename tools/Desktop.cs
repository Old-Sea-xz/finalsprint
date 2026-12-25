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
   string folder=Path.Combine(local,"FinalSprint","Player");
   Directory.CreateDirectory(folder);
   string html=Path.Combine(folder,"FinalSprint.html");
   Application.EnableVisualStyles();
   using(var singleton=new System.Threading.Mutex(false,"Local\\FinalSprintSync")){
    bool owner;
    try{owner=singleton.WaitOne(0);}catch(System.Threading.AbandonedMutexException){owner=true;}
    if(!owner){Launch(html,local);return;}
    try{
     byte[] secret=new byte[24];using(var rng=System.Security.Cryptography.RandomNumberGenerator.Create())rng.GetBytes(secret);
     string code=Lan.HexText(secret);
     using(var host=new Lan(folder,code,System.Net.IPAddress.Loopback,true)){
      string ips=String.Join(",",Array.ConvertAll(Lan.Interfaces(),ip=>"\""+ip+"\""));
      string source;
      using(var sr=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Player")))source=sr.ReadToEnd();
      try{
       File.WriteAllText(html,source.Replace("<body>","<body><script>window.finalSprintHost={ips:["+ips+"],code:'"+code+"'}</script>"));
       Launch(html,local);
       Application.Run(new SyncWindow(folder));
      }finally{File.WriteAllText(html,source);}
     }
    }finally{singleton.ReleaseMutex();}
   }
  } catch(Exception e) {MessageBox.Show(e.Message,"FinalSprint");}
 }
 static void Launch(string html,string local){
   string url=new Uri(html).AbsoluteUri;
   bool launched=false;
   foreach (string root in new[]{Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),local}) {
    string edge=Path.Combine(root,"Microsoft","Edge","Application","msedge.exe");
    if (File.Exists(edge)) {
     Process.Start(edge,"--app=\""+url+"\"");
     launched=true;break;
    }
   }
   if(!launched)Process.Start(new ProcessStartInfo(html){UseShellExecute=true});
 }
}
