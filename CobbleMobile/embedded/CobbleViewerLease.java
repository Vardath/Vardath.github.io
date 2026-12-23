package com.freerdp.freerdpcore.security;

import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Process-local, one-use permission to keep the ordinary RDP session open.
 *  The checker only performs a signed chat-pairing authorization probe.
 *  No Windows credentials, screen data, or remote-input API passes through it.
 */
public final class CobbleViewerLease {
    public static final String EXTRA="org.vardath.cobble.VIEWER_LEASE";
    private static final long VALID_MS=15000, POLL_MS=4000;
    public interface Checker { boolean authorised() throws Exception; }
    private static Ticket pending;
    private static final class Ticket {
        final String token=UUID.randomUUID().toString();
        final long expires=SystemClock.elapsedRealtime()+VALID_MS;
        final Checker checker;
        Ticket(Checker c){checker=c;}
    }
    public static synchronized String issue(Checker checker){
        if(checker==null)throw new SecurityException("Viewer authorization unavailable");
        pending=new Ticket(checker);return pending.token;
    }
    public static synchronized CobbleViewerLease consume(String token,Activity activity,Runnable deny){
        Ticket ticket=pending;pending=null;
        if(ticket==null||!ticket.token.equals(token)||ticket.expires<=SystemClock.elapsedRealtime())return null;
        return new CobbleViewerLease(ticket,activity,deny);
    }
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final Checker checker;
    private final Activity activity;
    private final Runnable deny;
    private volatile long expires;
    private volatile boolean closed,checking;
    private long next;
    private final Runnable tick=this::check;
    private CobbleViewerLease(Ticket ticket,Activity activity,Runnable deny){
        this.checker=ticket.checker;this.expires=ticket.expires;this.activity=activity;this.deny=deny;
        main.post(tick);
    }
    public boolean valid(){
        KeyguardManager lock=(KeyguardManager)activity.getSystemService(Context.KEYGUARD_SERVICE);
        return !closed&&SystemClock.elapsedRealtime()<expires&&lock!=null&&lock.isDeviceSecure()&&!lock.isDeviceLocked();
    }
    private void check(){
        if(closed)return;
        if(!valid()){fail();return;}
        long now=SystemClock.elapsedRealtime();
        if(!checking&&now>=next){
            checking=true;next=now+POLL_MS;
            worker.execute(()->{
                boolean ok=false;
                try{ok=checker.authorised();}catch(Exception ignored){}
                final boolean allowed=ok;
                main.post(()->{
                    if(closed)return;
                    if(!allowed||!valid()){fail();return;}
                    expires=SystemClock.elapsedRealtime()+VALID_MS;checking=false;
                });
            });
        }
        main.postDelayed(tick,250);
    }
    private void fail(){
        if(closed)return;
        close();deny.run();
    }
    public void close(){
        closed=true;main.removeCallbacks(tick);worker.shutdownNow();
    }
}
