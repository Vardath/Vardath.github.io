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
    private int certificateSeen=0,certificateAccepted=0,lastAcceptedCertWindow=-1;
    private String lastCertButtons="none observed";
    private String lastScreen="no screenshot yet",lastWindow="no window yet";
    private String lastControl="no control yet",lastKeyboard="no keyboard state yet";
    private SessionActivity viewerActivity;
    private static final String PACKAGE="org.vardath.cobblemobile";
    @Override public void onCreate(Bundle arguments){super.onCreate(arguments);args=arguments;start();}
    private void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    private void until(BooleanSupplier test,String why,long timeout){
        long end=SystemClock.elapsedRealtime()+timeout;
        while(SystemClock.elapsedRealtime()<end){if(test.getAsBoolean())return;SystemClock.sleep(150);}
        if(viewerActivity!=null)recordWindowState();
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
        for(AccessibilityNodeInfo n:nodes)if(n.getText()!=null&&!n.isPassword())content.append(n.getText()).append("\n");
        String text=content.toString();
        String expected=args.getString("rdp_sha256","").toLowerCase(Locale.ROOT).replace(":","");
        check(expected.matches("[0-9a-f]{64}"),"Owned fixture SHA-256 fingerprint missing");
        java.util.regex.Matcher fp=java.util.regex.Pattern.compile(
            "(?i)fingerprint\\s*:\\s*((?:[0-9a-f]{2}[:\\s]*){31}[0-9a-f]{2})(?![0-9a-f])").matcher(text);
        String actual=null;
        if(fp.find())actual=fp.group(1).replaceAll("[:\\s]","").toLowerCase(Locale.ROOT);
        else if(text.contains("-----BEGIN CERTIFICATE-----")){
            // Some native callback versions present PEM, not a digest.
            // Verify the actual parsed certificate against the same fixture pin.
            java.util.regex.Matcher pem=java.util.regex.Pattern.compile(
                "-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]+?-----END CERTIFICATE-----").matcher(text);
            if(pem.find())try{
                java.security.cert.Certificate cert=java.security.cert.CertificateFactory.getInstance("X.509")
                    .generateCertificate(new java.io.ByteArrayInputStream(pem.group().getBytes(java.nio.charset.StandardCharsets.US_ASCII)));
                byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(cert.getEncoded());
                StringBuilder hex=new StringBuilder();for(byte b:hash)hex.append(String.format(Locale.ROOT,"%02x",b&255));
                actual=hex.toString();
            }catch(java.security.GeneralSecurityException invalid){throw new AssertionError("Invalid owned fixture certificate");}
        }
        if(actual==null){lastAcceptedCertWindow=-1;return false;}
        certificateSeen++;
        check(text.contains("RDP-Server: 127.0.0.1:3389"),"Certificate dialog is not for the expected owned RDP listener");
        check(expected.equals(actual),"Owned RDP certificate SHA-256 mismatch; not accepted");
        // FreeRDP uses android.R.string.yes, which is "OK" on Android 15,
        // not the literal "yes". Match the exact positive button resource ID
        // AND the framework-resolved localized label, never arbitrary text.
        String label=getTargetContext().getString(android.R.string.yes).trim();
        String negative=getTargetContext().getString(android.R.string.no).trim();
        lastCertButtons=buttonDiagnostics(nodes,label,negative);
        if(root==null||root.getWindowId()==lastAcceptedCertWindow)return false;
        AccessibilityNodeInfo positive=null;
        for(AccessibilityNodeInfo n:nodes){
            if(isVerifiedPositive(n,label,root.getWindowId())){
                check(positive==null,"Ambiguous owned certificate positive button");
                positive=n;
            }
        }
        if(positive==null)return false;
        boolean clicked=positive.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        if(!clicked){
            // If the actual verified positive button lacks an accessibility
            // click action, use a real pointer tap inside its visible bounds.
            // Recheck the same node and active dialog window before tapping.
            AccessibilityNodeInfo current=getUiAutomation().getRootInActiveWindow();
            if(current==null||current.getWindowId()!=root.getWindowId()||
                    !positive.refresh()||!isVerifiedPositive(positive,label,root.getWindowId()))return false;
            android.graphics.Rect bounds=new android.graphics.Rect(),window=new android.graphics.Rect();
            positive.getBoundsInScreen(bounds);current.getBoundsInScreen(window);
            if(bounds.isEmpty()||!window.contains(bounds.centerX(),bounds.centerY()))return false;
            long now=SystemClock.uptimeMillis();
            MotionEvent down=MotionEvent.obtain(now,now,MotionEvent.ACTION_DOWN,bounds.centerX(),bounds.centerY(),0);
            MotionEvent up=MotionEvent.obtain(now,now+80,MotionEvent.ACTION_UP,bounds.centerX(),bounds.centerY(),0);
            down.setSource(InputDevice.SOURCE_TOUCHSCREEN);up.setSource(InputDevice.SOURCE_TOUCHSCREEN);
            try{
                boolean downSent=getUiAutomation().injectInputEvent(down,true);
                boolean upSent=getUiAutomation().injectInputEvent(up,true);
                clicked=downSent&&upSent;
            }finally{down.recycle();up.recycle();}
        }
        if(clicked){certificateAccepted++;lastAcceptedCertWindow=root.getWindowId();}
        return clicked;
    }
    private boolean isVerifiedPositive(AccessibilityNodeInfo node,String expectedLabel,int windowId){
        CharSequence text=node.getText(),kind=node.getClassName();
        return "android:id/button1".equals(node.getViewIdResourceName())&&node.getWindowId()==windowId
            &&node.isVisibleToUser()&&node.isEnabled()&&!node.isPassword()
            &&text!=null&&expectedLabel.equalsIgnoreCase(text.toString().trim())
            &&kind!=null&&kind.toString().endsWith("Button");
    }
    private String buttonDiagnostics(List<AccessibilityNodeInfo> nodes,String positive,String negative){
        StringBuilder out=new StringBuilder();int count=0;
        for(AccessibilityNodeInfo n:nodes){
            CharSequence kind=n.getClassName();String id=n.getViewIdResourceName();
            if((kind==null||!kind.toString().endsWith("Button"))&&
                (id==null||!id.startsWith("android:id/button")))continue;
            if(count++>=8)break;
            android.graphics.Rect bounds=new android.graphics.Rect();n.getBoundsInScreen(bounds);
            String text=n.isPassword()||n.getText()==null?"":n.getText().toString().trim();
            String label=text.equalsIgnoreCase(positive)?positive:text.equalsIgnoreCase(negative)?negative:"[other]";
            String safeId=id==null?"missing":id.startsWith("android:id/button")?id:"[other-id]";
            out.append(safeId).append('/').append(kind).append('/').append(label).append('/')
                .append(bounds.flattenToString()).append("/clickable=").append(n.isClickable())
                .append("/enabled=").append(n.isEnabled()).append("/visible=").append(n.isVisibleToUser()).append(';');
        }
        return out.length()==0?"none exposed":out.toString();
    }
    private void recordWindowState(){
        try{
            AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
            List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
            boolean cert=false,credential=false,connecting=false,error=false;
            for(AccessibilityNodeInfo n:nodes){
                CharSequence text=n.isPassword()?null:n.getText();
                if(text==null)continue;
                String v=text.toString().toLowerCase(Locale.ROOT);
                cert|=v.contains("fingerprint")||v.contains("certificate");
                credential|=v.contains("credentials")||v.contains("username");
                connecting|=v.contains("connecting");
                error|=v.contains("failed")||v.contains("error")||v.contains("unable");
            }
            final AtomicReference<String> viewState=new AtomicReference<>("no viewer");
            java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
            new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
                try{
                    if(viewerActivity!=null){
                        View view=viewerActivity.findViewById(R.id.sessionView);
                        viewState.set("finishing="+viewerActivity.isFinishing()+",focus="+viewerActivity.hasWindowFocus()+
                            ",view="+(view==null?"missing":view.getWidth()+"x"+view.getHeight()+"/visible="+view.isShown()));
                    }
                }finally{done.countDown();}
            });
            if(!done.await(700,java.util.concurrent.TimeUnit.MILLISECONDS))viewState.set("viewer UI did not respond to diagnostics");
            lastWindow="nodes="+nodes.size()+",certDialog="+cert+",credentials="+credential+",connecting="+connecting+
                ",error="+error+",certSeen="+certificateSeen+",certAccepted="+certificateAccepted+",certButtons="+lastCertButtons+","+viewState.get()+",control="+lastControl+",keyboard="+lastKeyboard;
        }catch(Exception e){lastWindow="window diagnostic unavailable: "+e.getClass().getSimpleName();}
    }
    // Capture only visible Android geometry on the UI thread. No test
    // assertion escapes a Looper callback and crashes the application.
    private android.graphics.Rect screenBounds(View v){
        if(v==null||!v.isShown()||v.getWidth()<=0||v.getHeight()<=0)return null;
        android.graphics.Rect rect=new android.graphics.Rect();
        if(!v.getLocalVisibleRect(rect)||rect.isEmpty())return null;
        int[] xy=new int[2];v.getLocationOnScreen(xy);rect.offset(xy[0],xy[1]);return rect;
    }
    private android.graphics.Rect readGeometry(Activity a,java.util.function.Supplier<View> selector,String name){
        AtomicReference<android.graphics.Rect> result=new AtomicReference<>();
        AtomicReference<String> diagnostic=new AtomicReference<>("UI did not answer");
        java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
        new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
            try{
                View v=selector.get();android.graphics.Rect rect=v!=null&&v.isEnabled()?screenBounds(v):null;
                diagnostic.set(v==null?"missing":v.getClass().getSimpleName()+",shown="+v.isShown()+
                    ",enabled="+v.isEnabled()+",size="+v.getWidth()+"x"+v.getHeight()+",bounds="+rect);
                result.set(rect);
            }catch(RuntimeException e){diagnostic.set(e.getClass().getSimpleName());}
            finally{done.countDown();}
        });
        try{done.await(1000,java.util.concurrent.TimeUnit.MILLISECONDS);}
        catch(InterruptedException e){Thread.currentThread().interrupt();}
        lastControl=name+":"+diagnostic.get();return result.get();
    }
    private android.graphics.Rect visibleViewport(Activity a){
        AtomicReference<android.graphics.Rect> result=new AtomicReference<>();
        java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
        new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
            try{
                android.graphics.Rect r=screenBounds(a.findViewById(R.id.sessionView));
                if(r==null)return;
                // The keyboard is deliberately a real overlay. Restrict the
                // pixel test to the visible remote surface, not the IME/bar.
                android.graphics.Rect keys=screenBounds(a.findViewById(R.id.extended_keyboard));
                if(keys!=null&&keys.top>r.top)r.bottom=Math.min(r.bottom,keys.top);
                View decor=a.getWindow().getDecorView();
                android.view.WindowInsets insets=decor.getRootWindowInsets();
                if(keys==null&&insets!=null&&android.os.Build.VERSION.SDK_INT>=30&&insets.isVisible(android.view.WindowInsets.Type.ime())){
                    int[] pos=new int[2];decor.getLocationOnScreen(pos);
                    int ime=insets.getInsets(android.view.WindowInsets.Type.ime()).bottom;
                    r.bottom=Math.min(r.bottom,pos[1]+decor.getHeight()-ime);
                }
                if(!r.isEmpty())result.set(r);
            }catch(RuntimeException ignored){}
            finally{done.countDown();}
        });
        try{done.await(1000,java.util.concurrent.TimeUnit.MILLISECONDS);}
        catch(InterruptedException e){Thread.currentThread().interrupt();}
        return result.get();
    }
    private boolean colorVisible(int wanted){
        android.graphics.Rect region=viewerActivity==null?null:visibleViewport(viewerActivity);
        if(region==null){lastScreen="remote viewport not visible";return false;}
        Bitmap bitmap=getUiAutomation().takeScreenshot();
        if(bitmap==null){lastScreen="screenshot unavailable";return false;}
        try {
            if(!region.intersect(0,0,bitmap.getWidth(),bitmap.getHeight())||region.width()<48||region.height()<48){
                lastScreen="remote visible viewport too small: "+region;return false;
            }
            int hits=0,total=0;java.util.Map<Integer,Integer> colors=new java.util.HashMap<>();
            int left=region.left+region.width()/4,right=region.right-region.width()/4;
            int top=region.top+region.height()/4,bottom=region.bottom-region.height()/4;
            int step=Math.max(4,Math.min(20,Math.min(right-left,bottom-top)/5));
            for(int x=left;x<right;x+=step)
              for(int y=top;y<bottom;y+=step){
                int c=bitmap.getPixel(x,y);total++;
                int bucket=c&0x00f0f0f0;colors.put(bucket,colors.getOrDefault(bucket,0)+1);
                if(Math.abs(Color.red(c)-Color.red(wanted))<22&&Math.abs(Color.green(c)-Color.green(wanted))<22&&Math.abs(Color.blue(c)-Color.blue(wanted))<22)hits++;
              }
            java.util.List<java.util.Map.Entry<Integer,Integer>> common=new java.util.ArrayList<>(colors.entrySet());
            common.sort((a,b)->Integer.compare(b.getValue(),a.getValue()));
            StringBuilder dominant=new StringBuilder();for(int i=0;i<Math.min(3,common.size());i++)dominant.append(String.format(Locale.ROOT,"#%06x:%d ",common.get(i).getKey(),common.get(i).getValue()));
            lastScreen=bitmap.getWidth()+"x"+bitmap.getHeight()+",viewport="+region+", expected="+String.format(Locale.ROOT,"#%06x",wanted&0xffffff)+", hits="+hits+"/"+total+", dominant="+dominant;
            return total>=16&&hits*2>total;
        } finally {bitmap.recycle();}
    }
    private void realTap(android.graphics.Rect bounds,String name){
        check(bounds!=null&&!bounds.isEmpty(),"No visible tap target: "+name);
        long t=SystemClock.uptimeMillis();
        MotionEvent down=MotionEvent.obtain(t,t,MotionEvent.ACTION_DOWN,bounds.centerX(),bounds.centerY(),0);
        down.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        MotionEvent up=null;
        try{
            boolean downSent=getUiAutomation().injectInputEvent(down,true);
            SystemClock.sleep(70);
            up=MotionEvent.obtain(t,SystemClock.uptimeMillis(),MotionEvent.ACTION_UP,bounds.centerX(),bounds.centerY(),0);
            up.setSource(InputDevice.SOURCE_TOUCHSCREEN);
            boolean upSent=getUiAutomation().injectInputEvent(up,true);
            check(downSent&&upSent,"Touch injection rejected: "+name);
        }finally{down.recycle();if(up!=null)up.recycle();}
    }
    private void tapControl(Activity a,java.util.function.Supplier<View> selector,String name){
        AtomicReference<android.graphics.Rect> prior=new AtomicReference<>(),stable=new AtomicReference<>();
        until(()->{
            android.graphics.Rect next=readGeometry(a,selector,name),before=prior.getAndSet(next);
            if(next!=null&&next.equals(before)){stable.set(next);return true;}
            return false;
        },"Visible stable viewer control unavailable: "+name,10000);
        realTap(stable.get(),name);
    }
    private void viewButton(Activity a,int id){
        String name=a.getResources().getResourceEntryName(id);
        tapControl(a,()->a.findViewById(id),name);
    }
    private boolean[] keyboardState(Activity a){
        AtomicReference<boolean[]> result=new AtomicReference<>(new boolean[]{false,false,false});
        java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
        new android.os.Handler(android.os.Looper.getMainLooper()).post(()->{
            try{
                boolean bar=screenBounds(a.findViewById(R.id.extended_keyboard))!=null;
                android.view.WindowInsets insets=a.getWindow().getDecorView().getRootWindowInsets();
                boolean ime=insets!=null&&android.os.Build.VERSION.SDK_INT>=30&&insets.isVisible(android.view.WindowInsets.Type.ime());
                result.set(new boolean[]{bar,ime,true});
            }catch(RuntimeException ignored){}
            finally{done.countDown();}
        });
        try{done.await(1000,java.util.concurrent.TimeUnit.MILLISECONDS);}
        catch(InterruptedException e){Thread.currentThread().interrupt();}
        boolean[] state=result.get();lastKeyboard="bar="+state[0]+",IME="+state[1]+",observed="+state[2];return state;
    }
    private boolean keyboardOpen(Activity a){boolean[] s=keyboardState(a);return s[2]&&s[0]&&s[1];}
    private boolean keyboardHidden(Activity a){boolean[] s=keyboardState(a);return s[2]&&!s[0]&&!s[1];}
    private void tapViewCenter(Activity a){
        android.graphics.Rect viewport=visibleViewport(a);
        realTap(viewport,"remote screen");
    }
    private SessionActivity openViewer(MainActivity chat){
        ActivityMonitor monitor=addMonitor(SessionActivity.class.getName(),null,false);
        button(chat,"Desktop view");
        Activity s=waitForMonitorWithTimeout(monitor,30000);removeMonitor(monitor);
        check(s instanceof SessionActivity,"Internal viewer did not open");
        viewerActivity=(SessionActivity)s;return viewerActivity;
    }
    private boolean clickWindowText(String text,boolean prefix){
        List<AccessibilityNodeInfo> all=new ArrayList<>();walk(getUiAutomation().getRootInActiveWindow(),all);
        for(AccessibilityNodeInfo n:all){
            if(n.getText()!=null&&(prefix?n.getText().toString().startsWith(text):n.getText().toString().equals(text))){
                for(AccessibilityNodeInfo node=n;node!=null;node=node.getParent())
                    if(node.isClickable()&&node.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
            }
        }
        return false;
    }
    private void clickText(String label,boolean prefix){
        until(()->clickWindowText(label,prefix),"Missing actionable UI label "+label,20000);
        waitForIdleSync();
    }
    private String ownedBookmarkDiagnostic(String label,String suffix){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(root==null)return "no active window";
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        int labelMatches=0,idMatches=0,both=0,visible=0,clickable=0;
        boolean setup=false;
        for(AccessibilityNodeInfo n:nodes){
            if(n.isPassword()||n.getWindowId()!=root.getWindowId())continue;
            String text=n.getText()==null?"":n.getText().toString().trim();
            String desc=n.getContentDescription()==null?"":n.getContentDescription().toString().trim();
            String id=n.getViewIdResourceName();
            if("Set up Windows desktop once".equalsIgnoreCase(text))setup=true;
            boolean matchesLabel=label==null||label.equalsIgnoreCase(text)||label.equalsIgnoreCase(desc);
            boolean matchesId=suffix==null||(id!=null&&id.endsWith(suffix));
            if(matchesLabel)labelMatches++;
            if(matchesId)idMatches++;
            if(matchesLabel&&matchesId){
                both++;
                if(n.isVisibleToUser()&&n.isEnabled())visible++;
                if(n.isClickable())clickable++;
            }
        }
        return "owned="+ownsChatWindow(root)+", setupTitle="+setup+
            ", labelMatches="+labelMatches+", idMatches="+idMatches+", both="+both+
            ", visibleEnabled="+visible+", clickable="+clickable;
    }
    private boolean ownedSetupTitle(){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!ownsChatWindow(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        for(AccessibilityNodeInfo n:nodes)
            if(n.getWindowId()==root.getWindowId()&&n.isVisibleToUser()&&!n.isPassword()&&n.getText()!=null&&
                "Set up Windows desktop once".equalsIgnoreCase(n.getText().toString().trim()))return true;
        return false;
    }
    /** UI-only owned bookmark setup. Never seed the real 3389 bookmark in Room. */
    private boolean clickOwnedBookmarkAction(String label,String resourceSuffix){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!ownsChatWindow(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        for(AccessibilityNodeInfo n:nodes){
            if(n.getWindowId()!=root.getWindowId()||!n.isVisibleToUser()||!n.isEnabled()||n.isPassword())continue;
            String text=n.getText()==null?"":n.getText().toString();
            String desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
            String id=n.getViewIdResourceName();
            if(resourceSuffix!=null&&(id==null||!id.endsWith(resourceSuffix)))continue;
            if(label!=null&&!label.equalsIgnoreCase(text.trim())&&!label.equalsIgnoreCase(desc.trim()))continue;
            for(AccessibilityNodeInfo target=n;target!=null&&target.getWindowId()==root.getWindowId();target=target.getParent()){
                if(target.isVisibleToUser()&&target.isEnabled()&&target.isClickable()){
                    if(target.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
                    android.graphics.Rect bounds=new android.graphics.Rect();target.getBoundsInScreen(bounds);
                    if(!bounds.isEmpty()){realTap(bounds,"owned bookmark control");return true;}
                }
            }
        }
        return false;
    }
    private void ownedBookmarkAction(String label,String suffix){
        try{until(()->clickOwnedBookmarkAction(label,suffix),"Owned bookmark action unavailable: "+label,15000);}
        catch(AssertionError failed){throw new AssertionError(failed.getMessage()+"; "+ownedBookmarkDiagnostic(label,suffix));}
        waitForIdleSync();
    }
    private boolean setOwnedBookmarkEdit(String value,boolean password){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!ownsChatWindow(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        AccessibilityNodeInfo edit=null;
        for(AccessibilityNodeInfo n:nodes){
            if(n.getWindowId()!=root.getWindowId()||!n.isVisibleToUser()||!n.isEnabled()||
                !n.isEditable()||n.isPassword()!=password)continue;
            if(edit!=null)return false;
            edit=n;
        }
        if(edit==null)return false;
        Bundle set=new Bundle();
        set.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,value);
        return edit.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,set);
    }
    private void editOwnedBookmarkPreference(String field,String value,boolean password,String confirm){
        ownedBookmarkAction(field,null);
        until(()->setOwnedBookmarkEdit(value,password),"Owned bookmark editor refused field: "+field,15000);
        ownedBookmarkAction(confirm,":id/button1");
    }
    private void setupOwnedBookmark(MainActivity chat,ManualBookmarkGateway gateway){
        check(gateway.findAll().isEmpty(),"Expected no saved bookmarks in fresh owned fixture");
        ActivityMonitor editorMonitor=addMonitor(com.freerdp.freerdpcore.presentation.BookmarkActivity.class.getName(),null,false);
        try{
            button(chat,"Desktop view");
            // The saved attachment UI may just have completed its last async
            // refresh. Retry at most once only on the actual front-desk
            // not-ready message and only while chat still has focus.
            boolean retried=false;
            long deadline=SystemClock.elapsedRealtime()+15000;
            while(!ownedSetupTitle()&&SystemClock.elapsedRealtime()<deadline){
                if(!retried&&chatHasFocus(chat)&&contains(chat,"Connect to your paired PC first.")){
                    retried=true;SystemClock.sleep(500);
                    if(chatHasFocus(chat)&&!ownedSetupTitle())button(chat,"Desktop view");
                }
                SystemClock.sleep(150);
            }
            check(ownedSetupTitle(),"Owned setup dialog missing; "+ownedBookmarkDiagnostic("Connection settings",":id/button1")+
                ", notReady="+contains(chat,"Connect to your paired PC first.")+
                ", denied="+contains(chat,"Desktop session not authorised or unavailable")+
                ", locked="+contains(chat,"Unlock a securely protected phone")+", chatFocus="+chatHasFocus(chat));
            // Native AlertDialog themes may transform button labels to
            // uppercase. Require the exact title, exact positive-button ID
            // and case-insensitive exact label; never click a random dialog.
            ownedBookmarkAction("Connection settings",":id/button1");
            Activity opened=waitForMonitorWithTimeout(editorMonitor,20000);
            check(opened instanceof com.freerdp.freerdpcore.presentation.BookmarkActivity,"Ordinary bookmark editor did not open");
        }finally{removeMonitor(editorMonitor);}
        String ok=getTargetContext().getString(android.R.string.ok);
        editOwnedBookmarkPreference(getTargetContext().getString(R.string.settings_label),"Owned RDP fixture",false,ok);
        editOwnedBookmarkPreference(getTargetContext().getString(R.string.settings_hostname),"127.0.0.1",false,ok);
        editOwnedBookmarkPreference(getTargetContext().getString(R.string.settings_port),"3389",false,ok);
        ownedBookmarkAction(getTargetContext().getString(R.string.settings_credentials),null);
        editOwnedBookmarkPreference(getTargetContext().getString(R.string.settings_username),"cobblefixture",false,ok);
        editOwnedBookmarkPreference("Remember Windows password (optional)","TestOnly4739",true,"Remember on Save");
        check(!getTargetContext().getSharedPreferences("TEMP",Context.MODE_PRIVATE).contains("bookmark.password"),
            "Password unexpectedly persisted in editor preferences");
        // Ordinary toolbar Save action; the Room database is only read below.
        ownedBookmarkAction(null,":id/action_save");
        until(()->chatHasFocus(chat),"Bookmark Save did not return to paired chat",20000);
        List<BookmarkBase> saved=gateway.findAll();
        check(saved.size()==1,"UI Save did not produce exactly one bookmark");
        BookmarkBase fixture=saved.get(0);
        check("Owned RDP fixture".equals(fixture.getLabel())&&"127.0.0.1".equals(fixture.getHostname())&&
            fixture.getPort()==3389&&"cobblefixture".equals(fixture.getUsername())&&
            "TestOnly4739".equals(fixture.getPassword()),"UI bookmark fields or explicit encrypted remember were not saved");
        android.content.SharedPreferences temp=getTargetContext().getSharedPreferences("TEMP",Context.MODE_PRIVATE);
        check(!temp.contains("bookmark.password")&&!temp.contains("bookmark.gateway_password"),
            "Plaintext editor password keys survived Save");
    }
    private boolean isDocumentPicker(AccessibilityNodeInfo root){
        if(root==null||root.getPackageName()==null)return false;
        String name=root.getPackageName().toString();
        return name.equals("com.google.android.documentsui")||name.equals("com.android.documentsui");
    }
    private boolean ownsChatWindow(AccessibilityNodeInfo root){
        return root!=null&&root.getPackageName()!=null&&root.getPackageName().toString().equals(getTargetContext().getPackageName());
    }
    private boolean isShareChooser(AccessibilityNodeInfo root){
        if(root==null||root.getPackageName()==null)return false;
        String name=root.getPackageName().toString();
        return name.equals("android")||name.equals("com.android.intentresolver")||name.equals("com.google.android.intentresolver");
    }
    private boolean clickOwnedShareTarget(String label){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!isShareChooser(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        for(AccessibilityNodeInfo n:nodes){
            if(n.getWindowId()!=root.getWindowId()||!n.isVisibleToUser()||n.isPassword())continue;
            String text=n.getText()==null?"":n.getText().toString();
            String desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
            if(!label.equals(text)&&!label.equals(desc)&&!desc.startsWith(label+",")&&!desc.startsWith(label+" "))continue;
            for(AccessibilityNodeInfo parent=n;parent!=null&&parent.getWindowId()==root.getWindowId();parent=parent.getParent()){
                if(parent.isVisibleToUser()&&parent.isEnabled()&&parent.isClickable()){
                    if(parent.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
                    android.graphics.Rect r=new android.graphics.Rect();parent.getBoundsInScreen(r);
                    if(!r.isEmpty()){realTap(r,"owned Sharesheet target");return true;}
                }
            }
        }
        return false;
    }
    private boolean clickPickerLabel(String label,boolean description){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!isDocumentPicker(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        for(AccessibilityNodeInfo n:nodes){
            CharSequence text=description?n.getContentDescription():n.getText();
            if(text==null||!label.equalsIgnoreCase(text.toString())||n.getWindowId()!=root.getWindowId())continue;
            for(AccessibilityNodeInfo node=n;node!=null&&node.getWindowId()==root.getWindowId();node=node.getParent()){
                if(node.isVisibleToUser()&&node.isEnabled()&&node.isClickable()&&node.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
            }
        }
        return false;
    }
    private String attachmentWindowDiagnostic(){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(root==null)return "no active accessibility window";
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        int screenshot=0,downloads=0,open=0,attach=0;
        String positive="none";
        for(AccessibilityNodeInfo n:nodes){
            if(n.isPassword())continue;
            String t=n.getText()==null?"":n.getText().toString();
            if(t.equals("CobbleScreenshotFixture.png"))screenshot++;
            if(t.equalsIgnoreCase("Downloads"))downloads++;
            if(t.equalsIgnoreCase("Open")||t.equalsIgnoreCase("Select"))open++;
            if(t.equalsIgnoreCase("Attach"))attach++;
            if("android:id/button1".equals(n.getViewIdResourceName())){
                android.graphics.Rect r=new android.graphics.Rect();n.getBoundsInScreen(r);
                positive="class="+n.getClassName()+",visible="+n.isVisibleToUser()+",enabled="+n.isEnabled()+",attachLabel="+t.equalsIgnoreCase("Attach")+",bounds="+r.toShortString();
            }
        }
        String kind=ownsChatWindow(root)?"owned app":isDocumentPicker(root)?"system document picker":isShareChooser(root)?"system Sharesheet":"other window";
        return kind+",nodes="+nodes.size()+",fixtureFile="+screenshot+",downloads="+downloads+",open/select="+open+",attach="+attach+",positive="+positive;
    }
    private void attachmentUntil(BooleanSupplier action,String phase,long timeout){
        try{until(action,"Attachment UI phase: "+phase,timeout);}
        catch(AssertionError failure){throw new AssertionError(failure.getMessage()+"; "+attachmentWindowDiagnostic());}
        waitForIdleSync();
    }
    private boolean confirmOwnedAttachment(int expectedCount){
        AccessibilityNodeInfo root=getUiAutomation().getRootInActiveWindow();
        if(!ownsChatWindow(root))return false;
        List<AccessibilityNodeInfo> nodes=new ArrayList<>();walk(root,nodes);
        boolean title=false,scope=false;AccessibilityNodeInfo positive=null;
        for(AccessibilityNodeInfo n:nodes){
            if(n.getWindowId()!=root.getWindowId()||!n.isVisibleToUser()||n.isPassword())continue;
            String t=n.getText()==null?"":n.getText().toString();
            if(t.equals("Attach "+expectedCount+" file(s)?"))title=true;
            if(t.contains("Conversation: General / Owned attachment fixture")&&t.contains("only when you press Send."))scope=true;
            if("android:id/button1".equals(n.getViewIdResourceName())&&t.equalsIgnoreCase("Attach")&&
                n.isEnabled()&&n.getClassName()!=null&&"android.widget.Button".contentEquals(n.getClassName())){
                check(positive==null,"Ambiguous owned attachment confirmation");positive=n;
            }
        }
        if(!title||!scope||positive==null)return false;
        if(positive.performAction(AccessibilityNodeInfo.ACTION_CLICK))return true;
        // The verified app-owned confirmation may require a real touch.
        android.graphics.Rect r=new android.graphics.Rect();positive.getBoundsInScreen(r);
        if(r.isEmpty())return false;
        realTap(r,"owned attachment confirmation");return true;
    }
    private android.net.Uri seedFile(String name,String mime,byte[] content)throws Exception{
        android.content.ContentResolver resolver=getTargetContext().getContentResolver();
        ContentValues values=new ContentValues();values.put(android.provider.MediaStore.Downloads.DISPLAY_NAME,name);
        values.put(android.provider.MediaStore.Downloads.MIME_TYPE,mime);
        values.put(android.provider.MediaStore.Downloads.RELATIVE_PATH,android.os.Environment.DIRECTORY_DOWNLOADS);
        values.put(android.provider.MediaStore.Downloads.IS_PENDING,1);
        android.net.Uri uri=resolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);
        check(uri!=null,"Cannot create fixture in Downloads");
        try(java.io.OutputStream out=resolver.openOutputStream(uri)){out.write(content);}
        values.clear();values.put(android.provider.MediaStore.Downloads.IS_PENDING,0);
        resolver.update(uri,values,null,null);return uri;
    }
    private MainActivity attachmentProof(MainActivity chat)throws Exception{
        button(chat,"Desktop chats");
        clickText("General (",true);clickText("Owned attachment fixture",false);
        until(()->contains(chat,"General / Owned attachment fixture"),"Shared chat selection missing",20000);
        byte[] png=android.util.Base64.decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aR28AAAAASUVORK5CYII=",android.util.Base64.DEFAULT);
        byte[] text="Owned fixture: Eight".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        android.net.Uri screenshot=seedFile("CobbleScreenshotFixture.png","image/png",png);
        android.net.Uri notes=seedFile("CobbleNotesFixture.txt","text/plain",text);
        byte[] png2=android.util.Base64.decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYPgPAAEDAQAIicLsAAAAAElFTkSuQmCC",android.util.Base64.DEFAULT);
        android.net.Uri second=seedFile("CobbleSecondScreenshot.png","image/png",png2);
        try{
            // Actual Android document picker: selection is explicit. The fixture
            // is in Downloads and may appear under Recent depending on system UI.
            main(()->{});SystemClock.sleep(800);
            button(chat,"Attach photos / files");
            attachmentUntil(()->isDocumentPicker(getUiAutomation().getRootInActiveWindow()),"document picker launch",15000);
            final boolean[] rootsOpened={false},downloadsOpened={false};
            attachmentUntil(()->{
                if(clickPickerLabel("CobbleScreenshotFixture.png",false))return true;
                if(!rootsOpened[0]&&clickPickerLabel("Show roots",true))rootsOpened[0]=true;
                if(!downloadsOpened[0]&&clickPickerLabel("Downloads",false))downloadsOpened[0]=true;
                return false;
            },"select exact synthetic screenshot",20000);
            // OPEN_DOCUMENT can either return immediately or present a
            // selection-confirmation action. Wait for the actual transition;
            // never click Open/Select in an unrelated app window.
            final boolean[] pickerConfirmed={false};
            attachmentUntil(()->{
                if(confirmOwnedAttachment(1))return true;
                if(!pickerConfirmed[0]&&(clickPickerLabel("Open",false)||clickPickerLabel("Select",false)))pickerConfirmed[0]=true;
                return false;
            },"confirm screenshot into the exact shared conversation",20000);
            until(()->contains(chat,"Files: CobbleScreenshotFixture.png"),"Picker selection was not copied",20000);
            field(chat,"Message to receptionist","Can you see my attachment?");
            button(chat,"Send / retry unsent request");
            until(()->contains(chat,"Yes. I can see CobbleScreenshotFixture.png"),"Screenshot not attached to original chat",40000);
            // Owned Android system Sharesheet with multiple original URIs.
            // Limit implicit package resolution to this owned fixture app.
            java.util.ArrayList<android.net.Uri> sharedFiles=new java.util.ArrayList<>();
            sharedFiles.add(notes);sharedFiles.add(second);
            Intent share=new Intent(Intent.ACTION_SEND_MULTIPLE).setPackage(getTargetContext().getPackageName())
                .setType("*/*").putParcelableArrayListExtra(Intent.EXTRA_STREAM,sharedFiles).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ClipData clip=ClipData.newUri(getTargetContext().getContentResolver(),"Owned files",notes);
            clip.addItem(new ClipData.Item(second));share.setClipData(clip);
            check(share.resolveActivity(getTargetContext().getPackageManager())!=null,"Owned share-multiple receiver unavailable");
            final MainActivity sender=chat;
            String appLabel=getTargetContext().getApplicationInfo().loadLabel(getTargetContext().getPackageManager()).toString();
            main(()->sender.startActivity(Intent.createChooser(share,"Cobble owned file fixture")));
            // On API/chooser variants a single explicitly restricted receiver
            // can be delivered without a separate actionable app-label row.
            // Still require the real exact two-file confirmation in our app.
            final boolean[] shareTargetSelected={false};
            attachmentUntil(()->{
                if(confirmOwnedAttachment(2))return true;
                if(!shareTargetSelected[0]&&clickOwnedShareTarget(appLabel))shareTargetSelected[0]=true;
                return false;
            },"select owned Sharesheet target and confirm exactly two files in the exact shared conversation",30000);
            until(()->contains(sender,"Files: CobbleNotesFixture.txt, CobbleSecondScreenshot.png"),"Multiple Sharesheet files not copied",20000);
            // No upload before Send; close the Activity, reload its exact
            // pending private spool and restore the same selected chat.
            main(sender::finish);
            MainActivity resumed=launch();
            until(()->contains(resumed,"Paired and connected")&&contains(resumed,"Files: CobbleNotesFixture.txt, CobbleSecondScreenshot.png")&&contains(resumed,"General / Owned attachment fixture"),"Multiple pending files did not survive Activity restart",30000);
            field(resumed,"Message to receptionist","Can you see my attachment?");
            button(resumed,"Send / retry unsent request");
            until(()->(contains(resumed,"Yes. I can see CobbleNotesFixture.txt, CobbleSecondScreenshot.png")||contains(resumed,"Yes. I can see CobbleSecondScreenshot.png, CobbleNotesFixture.txt")),"Shared original files not in original chat",40000);
            return resumed;
        }finally{
            getTargetContext().getContentResolver().delete(screenshot,null,null);
            getTargetContext().getContentResolver().delete(notes,null,null);
            getTargetContext().getContentResolver().delete(second,null,null);
        }
    }
    /** Observe a real automatic read without altering private flags or transport. */
    private boolean automaticReadInFlight(MainActivity chat){
        AtomicReference<Boolean> value=new AtomicReference<>(false);
        runOnMainSync(()->{
            try{
                java.lang.reflect.Field flag=MainActivity.class.getDeclaredField("pollInFlight");
                flag.setAccessible(true);value.set(flag.getBoolean(chat));
            }catch(ReflectiveOperationException e){throw new AssertionError("Automatic history state unavailable");}
        });
        return value.get();
    }
    private void proveForegroundDuringHistory(MainActivity chat){
        // Fixture marker only asks the owned host to briefly delay the next
        // authenticated automatic history read. No transport or UI mutation.
        android.util.Log.i("CobblePollFixture","DELAY_NEXT_OWNED_HISTORY");
        until(()->!automaticReadInFlight(chat),"Previous automatic read still active",10000);
        long deadline=SystemClock.elapsedRealtime()+20000,observed=0;
        while(SystemClock.elapsedRealtime()<deadline){
            if(automaticReadInFlight(chat)){
                if(observed==0)observed=SystemClock.elapsedRealtime();
                if(SystemClock.elapsedRealtime()-observed>=1000)break;
            }else observed=0;
            SystemClock.sleep(100);
        }
        check(observed!=0&&SystemClock.elapsedRealtime()-observed>=1000&&automaticReadInFlight(chat),
            "No sustained automatic signed history response wait");
        field(chat,"Message to receptionist","What if we keep a copper bell under a waterfall?");
        check(automaticReadInFlight(chat),"Delayed automatic history completed before user action");
        button(chat,"Send / retry unsent request");
        check(!chat.getSharedPreferences("paired",Context.MODE_PRIVATE).getString("unsent_id","").isEmpty(),
            "Foreground Send tap was discarded during automatic read");
        android.util.Log.i("CobblePollFixture","SEND_DURING_OWNED_HISTORY");
        until(()->contains(chat,"What if we keep a copper bell under a waterfall?")&&
            chat.getSharedPreferences("paired",Context.MODE_PRIVATE).getString("unsent_id","").isEmpty(),
            "Foreground request did not reach original signed conversation",30000);
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try{
            // The Android framework dialog positive ID is a necessary part of
            // the fixture-only trust-button selection. No text-only fallback.
            android.accessibilityservice.AccessibilityServiceInfo service=getUiAutomation().getServiceInfo();
            check(service!=null,"Owned UI automation service unavailable");
            service.flags|=android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            getUiAutomation().setServiceInfo(service);
            check((getUiAutomation().getServiceInfo().flags&android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS)!=0,
                "Could not request Android view IDs");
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
            proveForegroundDuringHistory(reopened);
            result.putString("chat_poll","Foreground request accepted during delayed signed automatic history and delivered to original conversation");
            if("true".equals(args.getString("attachments"))){chat=attachmentProof(reopened);result.putString("attachments","Owned Android picker and share attached original bytes to existing desktop conversation");}
            final MainActivity viewerChat=chat;
            if("true".equals(args.getString("viewer"))){
                ManualBookmarkGateway ownedBookmarks=new ManualBookmarkGateway(AppDatabase.getInstance(getTargetContext()).bookmarkDao());
                setupOwnedBookmark(chat,ownedBookmarks);
                // Simulate an obsolete saved connection ID after changing the
                // RDP port. The obsolete bookmark is loopback-only and no
                // listener is provisioned on this port. Never accept its use.
                BookmarkBase stale=new BookmarkBase();
                stale.setLabel("Obsolete owned fixture");stale.setHostname("127.0.0.1");stale.setPort(3390);
                stale.setUsername("cobblefixture");
                stale.getAdvancedSettings().setRedirectClipboard(false);
                stale.getAdvancedSettings().setRedirectSDCard(false);
                ownedBookmarks.insert(stale);
                long staleId=-1,fixtureId=-1;
                for(BookmarkBase candidate:ownedBookmarks.findAll()){
                    if("Obsolete owned fixture".equals(candidate.getLabel()))staleId=candidate.getId();
                    if("Owned RDP fixture".equals(candidate.getLabel()))fixtureId=candidate.getId();
                }
                check(staleId>0&&fixtureId>0&&staleId!=fixtureId,"Fixture bookmark IDs not distinct");
                check(chat.getSharedPreferences("paired",Context.MODE_PRIVATE).edit().putLong("viewer_bookmark",staleId).commit(),
                    "Could not seed obsolete saved bookmark preference");
                SessionActivity s=openViewer(chat);
                until(()->{acceptOwnedCertificate();return colorVisible(0xff0dcc4a);},"Remote fixture colour not displayed",90000);
                check(certificateAccepted>=1,"First owned session did not prove explicit certificate acceptance");
                result.putString("viewer_setup","First-time ordinary bookmark editor saved owned endpoint and remembered password; verified certificate and actual desktop");
                check(chat.getSharedPreferences("paired",Context.MODE_PRIVATE).getLong("viewer_bookmark",-1)==fixtureId,
                    "Obsolete bookmark ID reused instead of selected paired endpoint");
                result.putString("viewer_bookmark","Obsolete cached bookmark skipped; paired endpoint displayed");
                until(()->keyboardHidden(s),"Keyboard must be hidden initially",10000);
                tapViewCenter(s);
                until(()->colorVisible(0xffd2119a),"Remote fixture did not receive actual pointer click",15000);
                // Handle is gesture-driven (single confirmed tap), not an
                // OnClickListener. Real touch + stable child geometry proves
                // the same menu interaction an owner performs on a phone.
                viewButton(s,R.id.floating_toolbar_handle);
                viewButton(s,R.id.floating_toolbar_sys_keyboard);
                until(()->keyboardOpen(s),"Explicit keyboard open failed (key bar and IME)",15000);
                sendKeyDownUpSync(KeyEvent.KEYCODE_A);
                until(()->colorVisible(0xff164bd2),"Remote fixture did not receive keyboard input",15000);
                tapControl(s,()->{View bar=s.findViewById(R.id.extended_keyboard);
                    return bar==null?null:find(bar,v->v instanceof TextView&&((TextView)v).getText().toString().equals("Esc")&&v.isShown());
                },"popup Esc key");
                until(()->colorVisible(0xffed8a15),"Remote fixture did not receive Escape",15000);
                viewButton(s,R.id.floating_toolbar_sys_keyboard);
                until(()->keyboardHidden(s),"Explicit keyboard hide failed (key bar and IME)",15000);
                until(()->colorVisible(0xffed8a15),"Remote desktop not visible after keyboard hide",10000);
                main(s::finish);
                until(()->chatHasFocus(viewerChat),"Did not return to chat after disconnect",15000);
                SessionActivity again=openViewer(viewerChat);
                until(()->{acceptOwnedCertificate();return colorVisible(0xffed8a15)||colorVisible(0xff0dcc4a);},"Remote screen reconnect failed",90000);
                // Signed readiness probe only: use the normal device key and
                // certificate pin, without asking for a new physical code.
                SecureClient savedClient=new SecureClient("https://127.0.0.1:8768",args.getString("pin"));
                final String originalEpoch=savedClient.viewerEpoch();
                android.util.Log.i("CobbleLeaseFixture","DROP_ACTIVE_OWNED_VIEWER_BRIDGE");
                until(()->chatHasFocus(viewerChat),"Active viewer did not close during owned signed bridge outage",25000);
                AtomicReference<Boolean> outageEnded=new AtomicReference<>(false);
                runOnMainSync(()->outageEnded.set(again.isFinishing()||again.isDestroyed()));
                check(outageEnded.get(),"Viewer survived loss of signed authorization");
                android.util.Log.i("CobbleLeaseFixture","RESTORE_OWNED_VIEWER_BRIDGE");
                // The readiness probe waits for the same real listener,
                // persisted key and original pairing epoch; it neither pairs
                // nor starts a viewer. The actual UI then opens it normally.
                until(()->{
                    try{return originalEpoch.equals(savedClient.viewerEpoch());}
                    catch(Exception unavailable){return false;}
                },"Original saved pairing unavailable after bridge restart",30000);
                SessionActivity recovered=openViewer(viewerChat);
                until(()->{acceptOwnedCertificate();return colorVisible(0xffed8a15)||colorVisible(0xff0dcc4a);},
                    "Owned desktop did not reconnect after bridge recovery",90000);
                result.putString("viewer_network","Active viewer closed during bridge outage; saved pairing reopened actual desktop");
                // Host runner reacts only to this synthetic test marker and
                // revokes the actual signed pairing while RDP is foreground.
                android.util.Log.i("CobbleLeaseFixture","REVOKE_ACTIVE_OWNED_VIEWER");
                until(()->chatHasFocus(viewerChat),"Active viewer did not close after Cobble pairing revocation",25000);
                AtomicReference<Boolean> ended=new AtomicReference<>(false);
                runOnMainSync(()->ended.set(recovered.isFinishing()||recovered.isDestroyed()));
                check(ended.get(),"Revoked viewer Activity still active");
                // A saved bookmark and old Windows login must not reopen a
                // viewer after the authenticated Cobble pairing is revoked.
                ActivityMonitor deniedReopen=addMonitor(SessionActivity.class.getName(),null,false);
                try{
                    button(viewerChat,"Desktop view");
                    until(()->contains(viewerChat,"Desktop session not authorised or unavailable"),"Revoked saved viewer did not report denial",20000);
                    check(waitForMonitorWithTimeout(deniedReopen,1500)==null,"Revoked saved viewer reopened");
                    check(chatHasFocus(viewerChat),"Chat lost focus after denied viewer reopen");
                }finally{removeMonitor(deniedReopen);}
                result.putString("viewer_reopen","Saved viewer cannot reopen after actual host revocation");
                result.putString("viewer_lease","Active owned viewer closed after actual host pairing revocation");
                result.putString("viewer","Owned xrdp/TLS fixture displayed; actual pointer, keys, keyboard toggle and reconnect passed; no Windows or UAC claim");
            }
            result.putString("stream","Cobble instrumentation passed");
            finish(Activity.RESULT_OK,result);
        }catch(Throwable failure){
            if(viewerActivity!=null){recordWindowState();result.putString("viewer_diagnostic",lastWindow+"; "+lastScreen);}
            result.putString("stream","Cobble instrumentation failed: "+failure.toString());
            finish(Activity.RESULT_CANCELED,result);
        }
    }
    private boolean chatHasFocus(Activity chat){
        AtomicReference<Boolean> state=new AtomicReference<>(false);
        runOnMainSync(()->state.set(chat.hasWindowFocus()));return state.get();
    }
}
