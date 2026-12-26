package cn.finalsprint.offline;

import android.content.Context;
import android.net.wifi.WifiManager;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.net.InetAddress;

@CapacitorPlugin(name="DirectLink")
public class DirectLink extends Plugin {
    private DirectPeer peer;
    private String active;
    private WifiManager.MulticastLock multicast;
    private boolean paused;
    private synchronized void stop(){
        if(peer!=null){peer.close();peer=null;}
        if(multicast!=null&&multicast.isHeld())multicast.release();
        multicast=null;
    }
    @Override protected synchronized void handleOnPause(){paused=true;stop();}
    @Override protected synchronized void handleOnResume(){paused=false;notifyListeners("wake",new JSObject());}
    @Override protected void handleOnDestroy(){stop();}
    @PluginMethod public synchronized void end(PluginCall call){stop(); call.resolve();}
    @PluginMethod public synchronized void start(PluginCall call){
        if(paused){call.reject("请保持手机应用在前台");return;}
        try {
            String label=call.getString("name","");
            InetAddress ip=DirectPeer.wifi();
            if(peer==null||!label.equals(active)||!ip.equals(peer.address)){
                stop();
                try{
                    WifiManager wifi=(WifiManager)getContext().getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                    multicast=wifi.createMulticastLock("FinalSprint:direct");
                    multicast.acquire();
                }catch(RuntimeException ignored){}
                active=label;
                peer=new DirectPeer(label,ip,(id,body)->{
                    JSObject event=new JSObject();
                    event.put("id",id);event.put("body",body);
                    notifyListeners("message",event);
                });
            }
            JSObject result=new JSObject();result.put("ip",ip.getHostAddress());call.resolve(result);
        }catch(Exception e){stop();call.reject("请连接与电脑相同的 Wi-Fi，或打开个人热点。");}
    }
    @PluginMethod public synchronized void respond(PluginCall call){
        if(peer!=null)peer.reply(call.getString("id",""),call.getString("body",""));
        call.resolve();
    }
}
