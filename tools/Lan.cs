using System;
using System.Net;
using System.Net.Sockets;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using System.Drawing;

class Lan : IDisposable {
 static readonly Encoding Ascii=Encoding.ASCII;
 static readonly Regex Hex=new Regex("^[a-f0-9]{64}$");
 UdpClient discovery;
 void StartDiscovery(IPAddress address){
  if(address.Equals(IPAddress.Loopback))return;
  var socket=new UdpClient(new IPEndPoint(address,47831));
  discovery=socket;
  ThreadPool.QueueUserWorkItem(delegate{
   try{
    while(true){
     IPEndPoint peer=null;
     byte[] request=socket.Receive(ref peer);
     if(request.Length!=101||!Allowed(peer.Address))continue;
     string[] parts=Ascii.GetString(request).Split(':');
     if(parts.Length!=3||parts[0]!="FS1"||!Regex.IsMatch(parts[1],"^[a-f0-9]{32}$")||parts[2]!=Sign("discover:"+parts[1]))continue;
     var answer=Ascii.GetBytes(Sign("host:FS1:"+parts[1]+":"+address));
     socket.Send(answer,answer.Length,peer);
    }
   }catch(SocketException){}catch(ObjectDisposedException){}
  });
 }
 const int Limit=180*1024*1024;
 string address;
 readonly bool courseOnly;
 public Func<string,string> PairDesktop;
 TcpListener readOnly;
 public static IPAddress[] Interfaces(){
  return System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces()
    .Where(n=>n.OperationalStatus==System.Net.NetworkInformation.OperationalStatus.Up)
    .OrderByDescending(n=>n.GetIPProperties().GatewayAddresses.Count>0)
    .SelectMany(n=>n.GetIPProperties().UnicastAddresses.Select(a=>a.Address))
    .Where(a=>Allowed(a)&&!a.Equals(IPAddress.Loopback)).Distinct().ToArray();
 }
 void OnNetworkChange(object sender,EventArgs args){lock(seen)ClearShare();}

 string shareId;
 int shareSize;
 DateTime until;
 readonly Dictionary<int,string> parts=new Dictionary<int,string>();
 readonly System.Threading.Timer expiry;
 void ClearShare(){if(readOnly!=null){readOnly.Stop();readOnly=null;}shareId=null;shareSize=0;parts.Clear();}
 string ReadPart(string body){
  var fields=body.Split(':');
  int i;
  if(fields.Length!=3||!int.TryParse(fields[2],out i))return null;
  lock(seen){
   if(stopped||DateTime.UtcNow>=until||shareId!=fields[0]||!parts.ContainsKey(i))return null;
   return parts[i];
  }
 }
 string Stage(string[] x,int action){
  if(action==-5){
   if(x[3]==shareId)ClearShare();
  }else{

   if(action==-3){
    if(courseOnly){
     var host=Interfaces().FirstOrDefault(a=>a.ToString()==x[5]);
     if(host==null)return null;
     ClearShare();address=host.ToString();
     var listener=new TcpListener(host,47832);
     listener.ExclusiveAddressUse=true;listener.Start(6);readOnly=listener;
     ThreadPool.QueueUserWorkItem(delegate{Accept(listener);});
    }else{
     if(address=="127.0.0.1")return null;
     ClearShare();
    }
    shareId=x[3];until=DateTime.UtcNow.AddMinutes(10);
   }else{
    int split=x[5].IndexOf(':'),index;
    if(x[3]!=shareId||DateTime.UtcNow>=until||split<1||!int.TryParse(x[5].Substring(0,split),out index)||index<0||index>128||parts.ContainsKey(index))return null;
    string payload=x[5].Substring(split+1);
    if(payload.Length>1500000||payload.Length<40||shareSize+payload.Length>Limit)return null;
    parts.Add(index,payload);shareSize+=payload.Length;
   }
  }
  return Sign("reply:"+x[2]+":"+action+":"+address)+"\n"+action+"\n"+address;
 }
 readonly List<TcpListener> sockets=new List<TcpListener>();
 readonly Dictionary<string,long> seen=new Dictionary<string,long>();
 readonly Semaphore slots=new Semaphore(8,8);
 readonly string dir;
 readonly byte[] auth;
 bool stopped;
 public static string HexText(byte[] b){return BitConverter.ToString(b).Replace("-","").ToLowerInvariant();}
 public static bool Allowed(IPAddress a){
  byte[] b=a.GetAddressBytes();
  return b.Length==4&&(a.Equals(IPAddress.Loopback)||b[0]==10||b[0]==172&&b[1]>=16&&b[1]<=31||b[0]==192&&b[1]==168);
 }
 public Lan(string folder,string code,IPAddress ip,bool temporary=false){
  courseOnly=temporary;
  if(!Allowed(ip))throw new ArgumentException();
  using(var sha=SHA256.Create())auth=sha.ComputeHash(Ascii.GetBytes("auth:"+code));
  address=ip.ToString();
  expiry=new System.Threading.Timer(delegate{lock(seen){if(shareId!=null&&DateTime.UtcNow>=until)ClearShare();}},null,1000,1000);
  dir=Path.Combine(folder,Sign("archive"));
  if(!courseOnly)Directory.CreateDirectory(dir);
  try{
   foreach(var addr in new[]{IPAddress.Loopback,ip}.Distinct()){
    var listener=new TcpListener(addr,courseOnly?47832:47831);
    listener.ExclusiveAddressUse=true;
    listener.Start(10); sockets.Add(listener);
    ThreadPool.QueueUserWorkItem(delegate{Accept(listener);});
   }
   if(courseOnly)System.Net.NetworkInformation.NetworkChange.NetworkAddressChanged+=OnNetworkChange;else StartDiscovery(ip);
  }catch{Dispose();throw;}
 }
 public void Dispose(){if(courseOnly)System.Net.NetworkInformation.NetworkChange.NetworkAddressChanged-=OnNetworkChange;lock(seen){stopped=true;ClearShare();expiry.Dispose();if(discovery!=null)discovery.Close();foreach(var s in sockets)s.Stop();}}
 void Accept(TcpListener listener){
  try{while(true){
   TcpClient client=listener.AcceptTcpClient();
   if(!Allowed(((IPEndPoint)client.Client.RemoteEndPoint).Address)||!slots.WaitOne(0)){client.Close();continue;}
   ThreadPool.QueueUserWorkItem(delegate{try{using(client)Handle(client);}catch(Exception){}finally{slots.Release();}});
  }}catch(SocketException){}catch(ObjectDisposedException){}catch(InvalidOperationException){}
 }
 string Sign(string s){using(var h=new HMACSHA256(auth))return HexText(h.ComputeHash(Ascii.GetBytes(s)));}
 string Exchange(string body,bool local){
  if(body.Length<80&&body.Contains(":read:"))return ReadPart(body);
  string[] x=body.Split('\n');
  if(x.Length!=6||!Hex.IsMatch(x[0])||!Regex.IsMatch(x[2],"^[0-9a-f]{32}$")||!Hex.IsMatch(x[3]))return null;
  long now=(DateTime.UtcNow.Ticks-621355968000000000L)/10000,ts;
  int expected;
  if(!long.TryParse(x[1],out ts)||ts<now-120000||ts>now+120000||!int.TryParse(x[4],out expected))return null;
  string signature=Sign("request:"+body.Substring(65));
  int diff=0;for(int i=0;i<64;i++)diff|=signature[i]^x[0][i];
  if(diff!=0)return null;
  string file=Path.Combine(dir,x[3]+".dat");
  lock(seen){
   if(stopped||seen.ContainsKey(x[2]))return null;
   foreach(var k in seen.Where(p=>p.Value<now).Select(p=>p.Key).ToArray())seen.Remove(k);
   if(seen.Count>=4096)return null;
   seen.Add(x[2],ts+120000);
   if(expected==-7&&local&&!courseOnly){
    return Sign("reply:"+x[2]+":-7:"+address)+"\n-7\n"+address;
   }
   if(expected==-6){
    if(!local||!courseOnly||PairDesktop==null)return null;
   }else{
   if(expected<=-3&&expected>=-5)return local?Stage(x,expected):null;
   if(courseOnly)return null;
   int version=0;string data="";
   if(File.Exists(file)){
    string[] saved=File.ReadAllLines(file,Ascii);
    version=int.Parse(saved[0]);data=saved[1];
   }
   if(expected!=-1){
    data="";
    if(expected!=version)version=-2;
    else {
     if(Convert.FromBase64String(x[5]).Length<28)return null;
     version++;
     File.WriteAllText(file+".tmp",version+"\n"+x[5],Ascii);
     if(File.Exists(file))File.Replace(file+".tmp",file,null);else File.Move(file+".tmp",file);
    }
   }
   return Sign("reply:"+x[2]+":"+version+":"+data)+"\n"+version+"\n"+data;
   }
  }
  // Invoke the Windows UI only after releasing the listener lock.
  string pairing=PairDesktop(x[5]);
  return Sign("reply:"+x[2]+":-6:"+pairing)+"\n-6\n"+pairing;
 }
 static void Reply(NetworkStream s,int code,string data,int window=0){
  string head="HTTP/1.1 "+code+" "+(code==200?"OK":"Forbidden")+"\r\nAccess-Control-Allow-Origin: null\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Allow-Methods: POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: "+data.Length+"\r\n\r\n";
  byte[] b=Ascii.GetBytes(head+data);
  if(window==0){s.Write(b,0,b.Length);return;}
  // Native reader acknowledges each full window, limiting in-flight data on slow links.
  for(int pos=0;pos<b.Length;pos+=window){
   s.Write(b,pos,Math.Min(window,b.Length-pos));
   if(pos+window<=b.Length&&s.ReadByte()!=6)return;
  }
 }
 void Handle(TcpClient client){
  client.NoDelay=true;client.ReceiveTimeout=8000;client.SendTimeout=8000;
  using(var timer=new System.Threading.Timer(delegate{client.Close();},null,15000,Timeout.Infinite)){
   var stream=client.GetStream();
   var buf=new List<byte>();
   while(buf.Count<8192){
    int v=stream.ReadByte();if(v<0)return;
    buf.Add((byte)v);int n=buf.Count;
    if(n>=4&&v==10&&buf[n-2]==13&&buf[n-3]==10&&buf[n-4]==13)break;
   }
   if(buf.Count>=8192)return;
   var lines=Ascii.GetString(buf.ToArray()).Split(new[]{"\r\n"},StringSplitOptions.RemoveEmptyEntries);
   var headers=lines.Skip(1).Select(l=>l.Split(new[]{':'},2)).ToDictionary(k=>k[0].Trim().ToLowerInvariant(),k=>k[1].Trim());
   if(headers.ContainsKey("origin")&&headers["origin"]!="null"||headers.ContainsKey("transfer-encoding"))return;
   if(lines[0]=="OPTIONS /sync HTTP/1.1"){Reply(stream,200,"");return;}
   int size;
   if(lines[0]!="POST /sync HTTP/1.1"||!int.TryParse(headers["content-length"],out size)||size<65||size>8388608)return;
   byte[] data=new byte[size];int offset=0;
   while(offset<size){int count=stream.Read(data,offset,size-offset);if(count==0)return;offset+=count;}
   string reply=Exchange(Ascii.GetString(data),((IPEndPoint)client.Client.RemoteEndPoint).Address.Equals(IPAddress.Loopback));
   Reply(stream,reply==null?403:200,reply??"denied",headers.ContainsKey("x-fs-window")?(headers["x-fs-window"]=="1024"?1024:8192):0);
  }
 }
}
class SyncWindow:Form{
 readonly string folder;
 Lan server;
 string code;
 ComboBox ips=new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,Width=380};
 Button toggle=new Button{Text="开启同步",AutoSize=true};
 TextBox secret=new TextBox{ReadOnly=true,Width=380,UseSystemPasswordChar=true};
 Button copy=new Button{Text="复制配对码",AutoSize=true};
 Button show=new Button{Text="显示",AutoSize=true};
 Button reset=new Button{Text="更换配对码",AutoSize=true};
 Label status=new Label{AutoSize=true,MaximumSize=new Size(385,0)};
 Button qr=new Button{Text="手机扫码",AutoSize=true};
 public static Bitmap PairImage(string ip,string password){
  using(var generator=new QRCoder.QRCodeGenerator())
  using(var data=generator.CreateQrCode("FS1:"+ip+":"+password,QRCoder.QRCodeGenerator.ECCLevel.M))
  using(var image=new QRCoder.QRCode(data))return image.GetGraphic(7);
 }
 string trusted;
 CheckBox remember=new CheckBox{Text="下次在此专用网络打开时自动同步",AutoSize=true};
 string TrustFile{get{return Path.Combine(folder,"trusted-network.txt");}}
 public static string Profile(IPAddress ip){
  if(ip==null||IPAddress.Loopback.Equals(ip))return null;
  try{
   foreach(var n in System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces()){
    if(n.OperationalStatus!=System.Net.NetworkInformation.OperationalStatus.Up)continue;
    var props=n.GetIPProperties();
    if(!props.UnicastAddresses.Any(a=>a.Address.Equals(ip)))continue;
    using(var query=new System.Management.ManagementObjectSearcher(@"root\StandardCimv2","SELECT * FROM MSFT_NetConnectionProfile WHERE InterfaceIndex="+props.GetIPv4Properties().Index))
    using(var rows=query.Get()){
     if(rows.Count!=1)return null;
     foreach(System.Management.ManagementObject row in rows){
      Guid value;
      if(Convert.ToInt32(row["NetworkCategory"])==1&&Guid.TryParse(Convert.ToString(row["InstanceID"]),out value))return n.Id+"/"+value;
     }
    }
   }
  }catch(Exception){}
  return null;
 }
 void RefreshAddresses(){
  ips.Items.Clear();
  foreach(var ip in Dns.GetHostAddresses(Dns.GetHostName()).Where(Lan.Allowed).Distinct())ips.Items.Add(ip);
  if(!ips.Items.Contains(IPAddress.Loopback))ips.Items.Add(IPAddress.Loopback);
  ips.SelectedIndex=0;
 }
 void Forget(){
  if(File.Exists(TrustFile))File.Delete(TrustFile);
  remember.Checked=false;
 }
 void CheckNetwork(){
  if(server==null||IPAddress.Loopback.Equals(ips.SelectedItem))return;
  var ip=(IPAddress)ips.SelectedItem;
  if(!Dns.GetHostAddresses(Dns.GetHostName()).Contains(ip)||Profile(ip)!=trusted){
   Stop();RefreshAddresses();status.Text="网络已改变，已停止同步。请重新确认当前网络。";
  }
 }
 void Changed(object sender,EventArgs e){
  if(IsHandleCreated&&!IsDisposed)try{BeginInvoke(new Action(CheckNetwork));}catch(InvalidOperationException){}
 }
 public string PairDesktop(string address){
  if(!IsHandleCreated||IsDisposed)return "offline";
  if(InvokeRequired)return (string)Invoke(new Func<string,string>(PairDesktop),address);
  var ip=Lan.Interfaces().FirstOrDefault(a=>a.ToString()==address);
  if(ip==null)return "offline";
  if(server==null){
   if(!ips.Items.Contains(ip))RefreshAddresses();
   if(!ips.Items.Contains(ip))return "offline";
   ips.SelectedItem=ip;
   toggle.PerformClick();
  }
  if(server==null)return "offline";
  if(!ip.Equals(ips.SelectedItem))return "different";
  return code;
 }
 public SyncWindow(string root){
  folder=root;
  Text="期末速通 · 进度同步";Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);WindowState=FormWindowState.Minimized;Font=new Font("Microsoft YaHei UI",10);
  ClientSize=new Size(440,395);BackColor=Color.White;AutoScaleMode=AutoScaleMode.Dpi;
  var flow=new FlowLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(18),AutoScroll=true};
  Controls.Add(flow);
  flow.Controls.Add(new Label{Text="电脑地址　·　请选择与手机同网的 IPv4",AutoSize=true});
  RefreshAddresses();
  flow.Controls.Add(ips);flow.Controls.Add(toggle);flow.Controls.Add(qr);flow.SetFlowBreak(qr,true);
  flow.Controls.Add(remember);flow.SetFlowBreak(remember,true);
  qr.Click+=delegate{
   using(var image=PairImage(ips.SelectedItem.ToString(),code))
   using(var popup=new Form{Text="仅用自己的手机扫码 · 请勿分享",ClientSize=image.Size,StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false}){
    popup.Controls.Add(new PictureBox{Image=image,Dock=DockStyle.Fill});
    popup.ShowDialog(this);
   }
  };
  flow.Controls.Add(new Label{Text="配对码　·　请勿发给他人",AutoSize=true,Margin=new Padding(3,12,3,4)});
  flow.Controls.Add(secret);flow.Controls.Add(show);flow.Controls.Add(copy);flow.Controls.Add(reset);
  flow.SetFlowBreak(reset,true);flow.Controls.Add(status);
  toggle.Click+=delegate{
   if(server!=null){Stop();Forget();return;}
   try{
    var addr=(IPAddress)ips.SelectedItem;
    trusted=Profile(addr);
    if(remember.Checked&&trusted==null){status.Text="只能记住 Windows 已识别的专用网络。请取消勾选后手动开启。";return;}
    if(remember.Checked)File.WriteAllText(TrustFile,trusted);else Forget();
    server=new Lan(folder,code,addr);
    remember.Enabled=false;
    qr.Enabled=!IPAddress.Loopback.Equals(ips.SelectedItem);ips.Enabled=reset.Enabled=false;toggle.Text="停止同步";
    status.Text="已开启。电脑进度同步填 127.0.0.1 并粘贴配对码。手机可扫码配对。请保持此窗口开启。";
   }catch(Exception){status.Text="启动失败，请检查所选地址或另一个同步窗口是否已开启。";}
  };
  copy.Click+=delegate{try{Clipboard.SetText(code);status.Text="已复制。请仅粘贴到自己设备的配对框。";}catch{status.Text="无法复制，请点显示后手动输入。";}};
  show.Click+=delegate{secret.UseSystemPasswordChar=!secret.UseSystemPasswordChar;show.Text=secret.UseSystemPasswordChar?"显示":"隐藏";};
  reset.Click+=delegate{if(MessageBox.Show("旧码对应的中转进度将不再使用。请先完成同步。继续更换？","重新配对",MessageBoxButtons.YesNo)==DialogResult.Yes)LoadCode(true);};
  FormClosed+=delegate{System.Net.NetworkInformation.NetworkChange.NetworkAddressChanged-=Changed;Stop();};
  LoadCode(false);Stop();
  var clock=new System.Windows.Forms.Timer{Interval=6000};
  clock.Tick+=delegate{CheckNetwork();};clock.Start();
  System.Net.NetworkInformation.NetworkChange.NetworkAddressChanged+=Changed;
  Shown+=delegate{
   if(!File.Exists(TrustFile))return;
   string saved=File.ReadAllText(TrustFile);
   foreach(IPAddress addr in ips.Items)if(!String.IsNullOrEmpty(saved)&&Profile(addr)==saved){
    ips.SelectedItem=addr;remember.Checked=true;toggle.PerformClick();break;
   }
  };
 }
 void Stop(){
  if(server!=null)server.Dispose();server=null;remember.Enabled=true;
  secret.UseSystemPasswordChar=true;show.Text="显示";qr.Enabled=false;
  ips.Enabled=reset.Enabled=true;toggle.Text="开启同步";
  status.Text="自动同步进度尚未启动。单次传课请直接点播放器中的「生成课程二维码」。保持此窗口最小化即可。";
 }
 void LoadCode(bool renew){
  string path=Path.Combine(folder,"pair.bin");
  if(renew)Forget();
  if(renew||!File.Exists(path)){
   byte[] b=new byte[16];using(var rng=RandomNumberGenerator.Create())rng.GetBytes(b);
   File.WriteAllBytes(path,ProtectedData.Protect(b,null,DataProtectionScope.CurrentUser));
  }
  code=Lan.HexText(ProtectedData.Unprotect(File.ReadAllBytes(path),null,DataProtectionScope.CurrentUser));
  secret.Text=code;secret.UseSystemPasswordChar=true;show.Text="显示";
 }
}
