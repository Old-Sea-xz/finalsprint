package cn.finalsprint.offline;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** Foreground-only Wi-Fi peer. Only encrypted envelopes cross the WebView bridge. */
final class DirectPeer implements Closeable {
    interface Receiver { void deliver(String id, String body); }
    final InetAddress address;
    private final String name;
    private final ServerSocket listener = new ServerSocket();
    private final Receiver receiver;
    private volatile MulticastSocket mdns;
    private final ExecutorService workers = Executors.newFixedThreadPool(3);
    private final Semaphore slots = new Semaphore(3);
    private final Map<String,BlockingQueue<String>> pending = new ConcurrentHashMap<>();
    private final ScheduledExecutorService clock = Executors.newSingleThreadScheduledExecutor();

    static InetAddress wifi() throws IOException {
        for (NetworkInterface nic : Collections.list(NetworkInterface.getNetworkInterfaces())) {
            if (!nic.isUp() || !nic.getName().matches("(wlan|ap|swlan|wifi|softap|eth)[a-z0-9_-]*")) continue;
            for (InetAddress ip : Collections.list(nic.getInetAddresses()))
                if (ip instanceof Inet4Address && ip.isSiteLocalAddress()) return ip;
        }
        throw new IOException();
    }
    DirectPeer(String label, InetAddress ip, Receiver callback) throws IOException {
        if (!label.matches("fs-[a-f0-9]{20}")) throw new IOException();
        address=ip; name=label; receiver=callback;
        try {
            listener.setReuseAddress(true);
            listener.bind(new InetSocketAddress(ip,47835),6);
            new Thread(this::serve,"fs-direct").start();
            new Thread(this::announce,"fs-local").start();
        } catch (IOException e) { close(); throw e; }
    }
    private void serve() {
        while (!listener.isClosed()) {
            try {
                Socket client=listener.accept();
                if (!client.getInetAddress().isSiteLocalAddress() || !slots.tryAcquire()) { client.close(); continue; }
                try {
                    workers.execute(()->{
                        try (Socket s=client) {
                            ScheduledFuture<?> timeout=clock.schedule(()->{try{s.close();}catch(IOException ignored){}},40,TimeUnit.SECONDS);
                            try { handle(s); } finally { timeout.cancel(false); }
                        } catch(Exception ignored){} finally { slots.release(); }
                    });
                } catch (RejectedExecutionException e) { client.close(); slots.release(); }
            } catch (IOException ignored) { break; }
        }
    }
    private void handle(Socket s) throws Exception {
        s.setSoTimeout(6000);
        InputStream in=new BufferedInputStream(s.getInputStream());
        StringBuilder b=new StringBuilder();
        while (b.length()<8192) {
            int c=in.read(); if(c<0)return;
            b.append((char)c);
            if(c==10 && b.length()>=4 && b.substring(b.length()-4).equals("\r\n\r\n"))break;
        }
        if(b.length()>=8192)return;
        String[] lines=b.toString().split("\r\n");
        if(lines.length<2)return;
        Map<String,String> headers=new HashMap<>();
        for(int i=1;i<lines.length;i++){
            int sep=lines[i].indexOf(':');if(sep<1)return;
            if(headers.put(lines[i].substring(0,sep).trim().toLowerCase(Locale.ROOT),lines[i].substring(sep+1).trim())!=null)return;
        }
        String host=headers.get("host");
        if(!"null".equals(headers.get("origin")) || headers.containsKey("transfer-encoding")
            || (!(name+".local:47835").equals(host)&&!(address.getHostAddress()+":47835").equals(host)))return;
        String result="";
        if(lines[0].equals("POST /direct HTTP/1.1")){
            int n=Integer.parseInt(headers.get("content-length"));
            if(n<60 || n>8388608)return;
            byte[] data=new byte[n];
            new DataInputStream(in).readFully(data);
            String id=UUID.randomUUID().toString();
            BlockingQueue<String> answer=new ArrayBlockingQueue<>(1);
            pending.put(id,answer);
            try {
                receiver.deliver(id,new String(data,StandardCharsets.US_ASCII));
                result=answer.poll(32,TimeUnit.SECONDS);
                if(result==null||result.isEmpty())return;
            } finally { pending.remove(id); }
        } else if(!lines[0].equals("OPTIONS /direct HTTP/1.1"))return;
        String head="HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: null\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Allow-Methods: POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\nContent-Type: text/plain\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: "+result.length()+"\r\n\r\n";
        OutputStream out=s.getOutputStream();
        out.write(head.getBytes(StandardCharsets.US_ASCII));
        out.write(result.getBytes(StandardCharsets.US_ASCII));
        out.flush();
    }
    void reply(String id,String body) {
        BlockingQueue<String> answer=pending.get(id);
        if(answer!=null)answer.offer(body);
    }
    // Only advertise this session's random .local A record. No network enumeration.
    private void announce() {
        try (MulticastSocket sock=new MulticastSocket(null)) {
            mdns=sock;
            if(listener.isClosed())return;
            NetworkInterface nic=NetworkInterface.getByInetAddress(address);
            InetAddress group=InetAddress.getByName("224.0.0.251");
            sock.setReuseAddress(true);sock.bind(new InetSocketAddress(5353));
            sock.setNetworkInterface(nic);sock.setTimeToLive(255);
            sock.joinGroup(new InetSocketAddress(group,5353),nic);
            byte[] label=("\u0017"+name+"\u0005local\u0000").getBytes(StandardCharsets.US_ASCII);
            ByteArrayOutputStream buffer=new ByteArrayOutputStream();
            DataOutputStream out=new DataOutputStream(buffer);
            out.writeShort(0);out.writeShort(0x8400);out.writeShort(0);out.writeShort(1);out.writeInt(0);
            out.write(label);out.writeShort(1);out.writeShort(0x8001);out.writeInt(10);out.writeShort(4);out.write(address.getAddress());
            byte[] response=buffer.toByteArray();
            DatagramPacket multicast=new DatagramPacket(response,response.length,group,5353);
            sock.send(multicast);
            byte[] bytes=new byte[1536];
            long last=0;
            while(!listener.isClosed()){
                DatagramPacket packet=new DatagramPacket(bytes,bytes.length);sock.receive(packet);
                int off=12+label.length;
                if(packet.getLength()<off+4 || (bytes[2]&128)!=0 || !packet.getAddress().isSiteLocalAddress()
                   || bytes[off]!=0 || (bytes[off+1]!=1 && bytes[off+1]!=(byte)255))continue;
                if(!Arrays.equals(label,Arrays.copyOfRange(bytes,12,off)))continue;
                long now=System.currentTimeMillis();if(now-last<120)continue;last=now;
                if(packet.getPort()==5353&&(bytes[off+2]&128)==0)sock.send(multicast);
                else {
                    byte[] reply=response.clone();reply[0]=bytes[0];reply[1]=bytes[1];
                    sock.send(new DatagramPacket(reply,reply.length,packet.getAddress(),packet.getPort()));
                }
            }
        } catch(Exception ignored) { /* The phone also displays its LAN address. */ }
    }
    public void close() {
        try{listener.close();}catch(IOException ignored){}
        MulticastSocket socket=mdns;if(socket!=null)socket.close();
        workers.shutdownNow();clock.shutdownNow();
    }
}
