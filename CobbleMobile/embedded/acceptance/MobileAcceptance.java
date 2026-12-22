package org.vardath.cobblemobile;

import android.app.*;
import android.content.*;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.os.*;
import android.view.*;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import com.freerdp.freerdpcore.R;
import com.freerdp.freerdpcore.data.AppDatabase;
import com.freerdp.freerdpcore.domain.BookmarkBase;
import com.freerdp.freerdpcore.presentation.SessionActivity;
import com.freerdp.freerdpcore.services.ManualBookmarkGateway;

/** CI-only instrumentation; never included in production APK. */
public final class MobileAcceptance extends Instrumentation {
    private Bundle args;
    private static final String PACKAGE="org.vardath.cobblemobile";
    @Override public void onCreate(Bundle arguments){super.onCreate(arguments);args=arguments;start();}
    private void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    private void until(BooleanSupplier test,String why,long timeout){
        long end=SystemClock.elapsedRealtime()+timeout;
        while(SystemClock.elapsedRealtime()<end){if(test.getAsBoolean())return;SystemClock.sleep(150);}
        throw new AssertionError(why);
    }
    private void main(Runnable action){runOnMainSync(action);waitForIdleSync();}
    private View find(View v,java.util.function.Predicate<View> condition){
        if(condition.test(v))return v;
        if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;
            for(int i=0;i<g.getChildCount();i++){View hit=find(g.getChildAt(i),condition);if(hit!=null)return hit;}}
        return null;
    }
    private View find(Activity a,java.util.function.Predicate<View> predicate){
        AtomicReference<View> result=new AtomicReference<>();
        runOnMainSync(()->result.set(find(a.getWindow().getDecorView(),predicate)));
        return result.get();
    }
    private void field(Activity a,String hint,String value){
        View v=find(a,x->x instanceof EditText && ((EditText)x).getHint()!=null &&
            ((EditText)x).getHint().toString().startsWith(hint));
        check(v!=null,"Missing input "+hint);
        main(()->((EditText)v).setText(value));
    }
    private void button(Activity a,String label){
        View v=find(a,x->x instanceof Button&&((Button)x).getText().toString().equals(label));
        check(v!=null,"Missing button "+label);
        main(v::performClick);
    }
    private boolean contains(Activity a,String text){
        return find(a,v->v instanceof TextView && ((TextView)v).getText().toString().contains(text))!=null;
    }
    private MainActivity launch(){
        Intent intent=new Intent(getTargetContext(),MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return (MainActivity)startActivitySync(intent);
    }
    private static void walk(AccessibilityNodeInfo node,List<AccessibilityNodeInfo> all){
        if(node==null)return;all.add(node);
        for(int i=0;i<node.getChildCount();i++)walk(node.getChild(i),all);
    }
    private boolean acceptOwnedCertificate(){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        StringBuilder content=new StringBuilder();
        for(AccessibilityNodeInfo n:nodes)if(n.getText()!=null)content.append(n.getText()).append(" ");
        String actual=content.toString().toLowerCase(Locale.ROOT).replace(":","").replace(" ","");
        String sha256=args.getString("rdp_sha256","").toLowerCase(Locale.ROOT).replace(":","");
        String sha1=args.getString("rdp_sha1","").toLowerCase(Locale.ROOT).replace(":","");
        if(!actual.contains("fingerprint")||(!actual.contains(sha256)&&!actual.contains(sha1)))return false;
        check(sha256.length()==64&&sha1.length()==40,"Fixture certificate fingerprint missing");
        for(AccessibilityNodeInfo n:nodes){
            if(n.getText()!=null&&n.getText().toString().equalsIgnoreCase("yes")){
                return n.performAction(AccessibilityNodeInfo.ACTION_CLICK);
            }
        }
        return false;
    }
    private boolean colorVisible(int wanted){
        Bitmap bitmap=getUiAutomation().takeScreenshot();
        if(bitmap==null)return false;
        try {
            int hits=0,total=0;
            for(int x=bitmap.getWidth()/4;x<bitmap.getWidth()*3/4;x+=20)
              for(int y=bitmap.getHeight()/4;y<bitmap.getHeight()*3/4;y+=20){
                int c=bitmap.getPixel(x,y);total++;
                if(Math.abs(Color.red(c)-Color.red(wanted))<22&&Math.abs(Color.green(c)-Color.green(wanted))<22&&Math.abs(Color.blue(c)-Color.blue(wanted))<22)hits++;
              }
            return total>0&&hits*2>total;
        } finally {bitmap.recycle();}
    }
    private void viewButton(Activity a,int id){
        main(()->{View v=a.findViewById(id);check(v!=null&&v.isShown(),"Viewer button unavailable "+id);v.performClick();});
    }
    private boolean keyboardVisible(Activity a){
        AtomicReference<Boolean> r=new AtomicReference<>(false);
        runOnMainSync(()->r.set(a.findViewById(R.id.extended_keyboard).getVisibility()==View.VISIBLE));
        return r.get();
    }
    private void tapViewCenter(Activity a){
        AtomicReference<int[]> point=new AtomicReference<>();
        main(()->{View v=a.findViewById(R.id.sessionView);int[] xy=new int[2];v.getLocationOnScreen(xy);point.set(new int[]{xy[0]+v.getWidth()/2,xy[1]+v.getHeight()/2});});
        int[] p=point.get();long t=SystemClock.uptimeMillis();
        MotionEvent down=MotionEvent.obtain(t,t,MotionEvent.ACTION_DOWN,p[0],p[1],0);
        MotionEvent up=MotionEvent.obtain(t,t+80,MotionEvent.ACTION_UP,p[0],p[1],0);
        down.setSource(InputDevice.SOURCE_TOUCHSCREEN);up.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        try{check(getUiAutomation().injectInputEvent(down,true),"Remote click down rejected");
            check(getUiAutomation().injectInputEvent(up,true),"Remote click up rejected");}
        finally{down.recycle();up.recycle();}
    }
    private SessionActivity openViewer(MainActivity chat){
        ActivityMonitor monitor=addMonitor(SessionActivity.class.getName(),null,false);
        button(chat,"Desktop view");
        Activity s=waitForMonitorWithTimeout(monitor,30000);removeMonitor(monitor);
        check(s instanceof SessionActivity,"Internal viewer did not open");
        return (SessionActivity)s;
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try{
            check(args.getString("pin","").matches("[a-f0-9]{64}"),"Missing owned fixture chat pin");
            check(args.getString("code","").length()>20,"Missing owned fixture pairing code");
            MainActivity chat=launch();
            field(chat,"Desktop HTTPS","https://127.0.0.1:8768");
            field(chat,"Desktop certificate",args.getString("pin"));
            field(chat,"One-time code",args.getString("code"));
            button(chat,"Pair / reconnect");
            final MainActivity paired=chat;
            until(()->contains(paired,"Paired and connected"),"Actual Android pairing failed",30000);
            field(chat,"Message to receptionist","What if we write a tale about a silver forest?");
            button(chat,"Send / retry unsent request");
            until(()->contains(paired,"Fixture: Your silver forest idea is saved."),"Actual Android chat reply missing",30000);
            main(chat::finish);
            chat=launch();
            final MainActivity reopened=chat;
            until(()->contains(reopened,"Fixture: Your silver forest idea is saved."),"Saved Android key reconnect failed",30000);
            result.putString("chat","Actual Android UI, pinned HTTPS pairing, AndroidKeyStore and persistent reconnect passed");
            if("true".equals(args.getString("viewer"))){
                // Fixture bookmark is seeded through upstream's own database API. UI bookmark editor remains a separate manual gate.
                BookmarkBase fixture=new BookmarkBase();
                fixture.setLabel("Owned RDP fixture");fixture.setHostname("127.0.0.1");fixture.setPort(3389);
                fixture.setUsername("cobblefixture");fixture.setPassword("TestOnly4739");
                fixture.getAdvancedSettings().setRedirectClipboard(false);
                fixture.getAdvancedSettings().setRedirectSDCard(false);
                new ManualBookmarkGateway(AppDatabase.getInstance(getTargetContext()).bookmarkDao()).insert(fixture);
                SessionActivity s=openViewer(chat);
                until(()->{acceptOwnedCertificate();return colorVisible(0xff0dcc4a);},"Remote fixture colour not displayed",90000);
                check(!keyboardVisible(s),"Keyboard must be hidden initially");
                tapViewCenter(s);
                until(()->colorVisible(0xffd2119a),"Remote fixture did not receive actual pointer click",15000);
                viewButton(s,R.id.floating_toolbar_handle);
                viewButton(s,R.id.floating_toolbar_sys_keyboard);
                until(()->keyboardVisible(s),"Explicit keyboard open failed",10000);
                sendKeyDownUpSync(KeyEvent.KEYCODE_A);
                until(()->colorVisible(0xff164bd2),"Remote fixture did not receive keyboard input",15000);
                View escape=find(s,v->v instanceof TextView&&((TextView)v).getText().toString().equals("Esc")&&v.isShown());
                check(escape!=null,"Visible popup Esc key missing");
                main(escape::performClick);
                until(()->colorVisible(0xffed8a15),"Remote fixture did not receive Escape",15000);
                viewButton(s,R.id.floating_toolbar_sys_keyboard);
                until(()->!keyboardVisible(s),"Explicit keyboard hide failed",10000);
                main(s::finish);
                until(()->chatHasFocus(reopened),"Did not return to chat after disconnect",15000);
                SessionActivity again=openViewer(reopened);
                until(()->{acceptOwnedCertificate();return colorVisible(0xffed8a15)||colorVisible(0xff0dcc4a);},"Remote screen reconnect failed",90000);
                main(again::finish);
                result.putString("viewer","Owned xrdp/TLS fixture displayed; actual pointer, keys, keyboard toggle and reconnect passed; no Windows or UAC claim");
            }
            result.putString("stream","Cobble instrumentation passed");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable failure){
            result.putString("stream","Cobble instrumentation failed: "+failure.toString());
            finish(Activity.RESULT_CANCELED,result);
        }
    }
    private boolean chatHasFocus(Activity chat){
        AtomicReference<Boolean> state=new AtomicReference<>(false);
        runOnMainSync(()->state.set(chat.hasWindowFocus()));return state.get();
    }
}
