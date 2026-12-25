package cn.finalsprint.offline;

import android.content.ClipData;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Environment;
import android.provider.OpenableColumns;
import androidx.core.content.FileProvider;
import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

// Capacitor（MIT）收件，AndroidX FileProvider（Apache-2.0）授予单个分享文件的临时读权限。
@CapacitorPlugin(name = "SprintFiles")
public class SprintFiles extends Plugin {
    private final ExecutorService io = Executors.newSingleThreadExecutor();


    private final ExecutorService network = Executors.newFixedThreadPool(2);
    @PluginMethod
    public void printExam(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            try {
                android.print.PrintManager manager = (android.print.PrintManager)
                    getActivity().getSystemService(android.content.Context.PRINT_SERVICE);
                String title = "FinalSprint";
                manager.print(title, getBridge().getWebView().createPrintDocumentAdapter(title),
                    new android.print.PrintAttributes.Builder().setMediaSize(android.print.PrintAttributes.MediaSize.ISO_A4).build());
                call.resolve();
            } catch (Exception e) { call.reject("无法启动系统打印服务"); }
        });
    }

    @PluginMethod
    public void discover(PluginCall call) {
        network.execute(() -> {
            String challenge=call.getString("challenge","");
            try(java.net.DatagramSocket socket=new java.net.DatagramSocket()){
                if(!challenge.matches("FS1:[0-9a-f]{32}:[0-9a-f]{64}"))throw new IOException();
                byte[] payload=challenge.getBytes(StandardCharsets.US_ASCII);
                socket.setBroadcast(true);
                for(java.net.NetworkInterface nic:java.util.Collections.list(java.net.NetworkInterface.getNetworkInterfaces())){
                    if(!nic.isUp()||nic.isLoopback()||!nic.getName().startsWith("wlan"))continue;
                    for(java.net.InterfaceAddress a:nic.getInterfaceAddresses()){
                        if(a.getBroadcast()!=null&&a.getAddress().isSiteLocalAddress()){
                            socket.send(new java.net.DatagramPacket(payload,payload.length,a.getBroadcast(),47831));
                        }
                    }
                }
                JSArray replies=new JSArray();
                long end=android.os.SystemClock.elapsedRealtime()+1300;
                socket.setSoTimeout(300);
                while(android.os.SystemClock.elapsedRealtime()<end&&replies.length()<8){
                    java.net.DatagramPacket packet=new java.net.DatagramPacket(new byte[180],180);
                    try{socket.receive(packet);}catch(java.net.SocketTimeoutException ignored){continue;}
                    if(packet.getAddress().isSiteLocalAddress()&&packet.getPort()==47831){
                        JSObject row=new JSObject();
                        row.put("ip",packet.getAddress().getHostAddress());
                        row.put("proof",new String(packet.getData(),0,packet.getLength(),StandardCharsets.US_ASCII));
                        replies.put(row);
                    }
                }
                JSObject out=new JSObject();out.put("replies",replies);call.resolve(out);
            }catch(Exception ex){call.reject("未找到已配对电脑");}
        });
    }

    @Override
    protected void handleOnDestroy(){
        io.shutdownNow();network.shutdownNow();super.handleOnDestroy();
    }
    // Native transport for the signed, encrypted progress envelope only.
    @PluginMethod
    public void lan(PluginCall call) {
        network.execute(() -> {
            java.util.Timer deadline=new java.util.Timer(true);
            try (java.net.Socket socket = new java.net.Socket()) {
                deadline.schedule(new java.util.TimerTask(){
                    public void run(){try{socket.close();}catch(IOException ignored){}}
                },15000);
                String ip = call.getString("ip", "");
                String body = call.getString("body", "");
                if (!ip.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}") || body.length()>8388608 ||
                    body.length()<64 || !body.substring(0,64).matches("[a-f0-9]{64}"))
                    throw new IOException();
                byte[] address = new byte[4];
                int i=0;
                for (String part : ip.split("\\.")) {
                    int v=Integer.parseInt(part);
                    if(v>255)throw new IOException();
                    address[i++]=(byte)v;
                }
                java.net.InetAddress peer = java.net.InetAddress.getByAddress(address);
                if(!peer.isSiteLocalAddress() || !peer.getHostAddress().equals(ip))throw new IOException();
                int port=call.getBoolean("temporary",false)?47832:47831;
                socket.connect(new java.net.InetSocketAddress(peer,port),4500);
                socket.setSoTimeout(8000);
                socket.setTcpNoDelay(true);
                int window=call.getBoolean("small",false)?1024:8192;
                byte[] payload=body.getBytes(StandardCharsets.US_ASCII);
                String header="POST /sync HTTP/1.1\r\nHost: "+ip+":"+port+"\r\nConnection: close\r\nX-FS-Window: "+window+"\r\nContent-Length: "+payload.length+"\r\n\r\n";
                socket.getOutputStream().write(header.getBytes(StandardCharsets.US_ASCII));
                socket.getOutputStream().write(payload);
                java.io.ByteArrayOutputStream bytes=new java.io.ByteArrayOutputStream();
                byte[] buf=new byte[16384];
                InputStream in=socket.getInputStream();
                int count;
                while((count=in.read(buf))!=-1){
                    if(bytes.size()+count>8392000)throw new IOException();
                    bytes.write(buf,0,count);
                    if(bytes.size()%window==0)socket.getOutputStream().write(6);
                }
                String res=bytes.toString("US-ASCII");
                int start=res.indexOf("\r\n\r\n");
                if(start<0 || !(res.startsWith("HTTP/1.1 200 ")||res.startsWith("HTTP/1.1 403 ")))throw new IOException();
                JSObject out=new JSObject();
                String text=res.substring(start+4);
                if(!res.substring(0,start).endsWith("Content-Length: "+text.length()))throw new IOException();
                out.put("encoded",android.util.Base64.encodeToString(text.getBytes(StandardCharsets.US_ASCII),android.util.Base64.URL_SAFE|android.util.Base64.NO_WRAP));
                call.resolve(out);
            } catch(Exception ex) {call.reject("无法连接局域网");} finally {deadline.cancel();}
        });
    }
    private File inbox() {
        return new File(getContext().getNoBackupFilesDir(), "incoming");
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        Uri uri;
        if (Intent.ACTION_SEND.equals(intent.getAction())) {
            Object stream = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            uri = stream instanceof Uri ? (Uri) stream : null;
            if (uri == null && intent.getClipData() != null && intent.getClipData().getItemCount() > 0) {
                uri = intent.getClipData().getItemAt(0).getUri();
            }
        } else if (Intent.ACTION_VIEW.equals(intent.getAction())) {
            uri = intent.getData();
        } else return;
        final Uri input = uri;
        io.execute(() -> {
            try {
                receive(input);
                notifyListeners("incoming", new JSObject(), true);
            } catch (Exception error) {
                JSObject message = new JSObject();
                message.put("message", error.getMessage() == null ? "无法读取分享文件，请从文件管理器重新打开。" : error.getMessage());
                notifyListeners("fileError", message, true);
            }
        });
        // 防止屏幕旋转或返回前台时再次消费上一个 Intent。
        getActivity().setIntent(new Intent(getActivity(), MainActivity.class));
    }

    private void receive(Uri uri) throws IOException {
        if (uri == null) throw new IOException("没有收到可读取的文件。");
        String name = null;
        if ("content".equals(uri.getScheme()) && !getContext().getPackageName().concat(".fileprovider").equals(uri.getAuthority())) {
            try (Cursor cursor = getContext().getContentResolver().query(uri,
                    new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (cursor != null && cursor.moveToFirst()) name = cursor.getString(0);
            } catch (IllegalArgumentException | UnsupportedOperationException ignored) {
                // 某些来源不提供显示名称列，仍可从 URI 末段取得真实文件名。
            }
        } else if ("file".equals(uri.getScheme()) && uri.getPath() != null) {
            String external = Environment.getExternalStorageDirectory().getCanonicalPath() + "/";
            if (!new File(uri.getPath()).getCanonicalPath().startsWith(external)) throw new IOException("请从共享文件夹打开课程或进度。");
        } else throw new IOException("请选择本机课程包或进度文件。");
        if (name == null || name.isEmpty()) {
            String last = uri.getLastPathSegment();
            if (last != null) name = new File(last).getName();
        }
        if (name == null || name.contains("/") || name.contains("\\") || name.length() > 180) throw new IOException("无法识别分享文件名。");
        String lower = name.toLowerCase(Locale.ROOT);
        if (!lower.endsWith(".frev") && !lower.endsWith(".frev-sync")) throw new IOException("请选择 .frev 课程包或 .frev-sync 进度文件。");
        File dir = new File(inbox(), UUID.randomUUID().toString());
        if (!dir.mkdirs()) throw new IOException("收件空间不足。");
        File part = new File(dir, ".receiving");
        boolean committed = false;
        try (InputStream in = getContext().getContentResolver().openInputStream(uri);
             FileOutputStream out = new FileOutputStream(part)) {
            if (in == null) throw new IOException("来源应用没有提供文件内容。");
            byte[] buffer = new byte[65536];
            long bytes = 0;
            int n;
            while ((n = in.read(buffer)) != -1) {
                bytes += n;
                if (bytes > 1024L * 1024 * 1024) throw new IOException("文件超过 1 GiB，无法导入。");
                out.write(buffer, 0, n);
            }
            out.getFD().sync();
            if (bytes == 0 || !part.renameTo(new File(dir, name))) throw new IOException("文件为空或保存失败。");
            committed = true;
        } finally {
            if (!committed) { part.delete(); dir.delete(); }
        }
    }

    @PluginMethod
    public void pending(PluginCall call) {
        io.execute(() -> {
            JSArray files = new JSArray();
            File[] dirs = inbox().listFiles(File::isDirectory);
            if (dirs != null) {
                Arrays.sort(dirs, Comparator.comparingLong(File::lastModified).thenComparing(File::getName));
                for (File dir : dirs) {
                    File[] contents = dir.listFiles(file -> file.isFile() && !file.getName().equals(".receiving"));
                    if (contents == null || contents.length == 0) continue;
                    JSObject entry = new JSObject();
                    entry.put("id", dir.getName());
                    entry.put("name", contents[0].getName());
                    entry.put("path", contents[0].getAbsolutePath());
                    files.put(entry);
                }
            }
            JSObject data = new JSObject();
            data.put("files", files);
            call.resolve(data);
        });
    }

    @PluginMethod
    public void acknowledge(PluginCall call) {
        String id = call.getString("id", "");
        if (!id.matches("[0-9a-f-]{36}")) { call.reject("无效收件编号。"); return; }
        io.execute(() -> {
            File dir = new File(inbox(), id);
            File[] files = dir.listFiles();
            if (files != null) for (File file : files) if (!file.delete()) { call.reject("收件确认失败。"); return; }
            if (dir.exists() && !dir.delete()) { call.reject("收件确认失败。"); return; }
            call.resolve();
        });
    }

    @PluginMethod
    public void share(PluginCall call) {
        String name = call.getString("name", "");
        String content = call.getString("text");
        if (!name.endsWith(".frev-sync") || name.contains("/") || name.contains("\\") || name.length() > 180 || content == null) {
            call.reject("请选择有效的进度文件。"); return;
        }
        io.execute(() -> {
            try {
                File shared = new File(getContext().getCacheDir(), "progress-share");
                if (!shared.isDirectory() && !shared.mkdirs()) throw new IOException("无法创建分享文件。");
                File[] prior = shared.listFiles(File::isDirectory);
                if (prior != null) for (File dir : prior) {
                    if (System.currentTimeMillis() - dir.lastModified() < 86400000L) continue;
                    File[] expired = dir.listFiles();
                    if (expired != null) for (File file : expired) file.delete();
                    dir.delete();
                }
                File dir = new File(shared, UUID.randomUUID().toString());
                if (!dir.mkdirs()) throw new IOException("无法创建分享文件。");
                File file = new File(dir, name);
                try (FileOutputStream out = new FileOutputStream(file)) { out.write(content.getBytes(StandardCharsets.UTF_8)); }
                Uri uri = FileProvider.getUriForFile(getContext(), getContext().getPackageName() + ".fileprovider", file);
                Intent send = new Intent(Intent.ACTION_SEND).setType("application/octet-stream")
                    .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                send.setClipData(ClipData.newRawUri("复习进度", uri));
                getActivity().runOnUiThread(() -> {
                    try { getActivity().startActivity(Intent.createChooser(send, "分享复习进度")); call.resolve(); }
                    catch (Exception e) { call.reject("系统无法打开分享面板。", e); }
                });
            } catch (Exception error) { call.reject("无法导出进度。", error); }
        });
    }
}
