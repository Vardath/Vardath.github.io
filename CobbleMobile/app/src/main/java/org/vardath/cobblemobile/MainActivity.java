package org.vardath.cobblemobile;

import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

public final class MainActivity extends Activity {
    private EditText endpoint,pin,code,prompt,desktop;
    private TextView status,transcript; private ScrollView scroll; private LinearLayout pairingPanel;
    private final ExecutorService network=Executors.newSingleThreadExecutor();
    private volatile SecureClient client;
    private volatile boolean busy=false;
    private CheckBox workMode; private final android.os.Handler poll=new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable refreshTask=new Runnable(){public void run(){ if(client!=null&&!busy){busy=true;network.execute(()->{try{display(client.history());}catch(Exception e){report("Connection interrupted; refresh to reconnect.");}finally{busy=false;}});}poll.postDelayed(this,5000);}};
    private android.content.SharedPreferences prefs;
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        prefs=getSharedPreferences("paired",MODE_PRIVATE);
        LinearLayout layout=new LinearLayout(this); layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(18,18,18,18);
        TextView title=new TextView(this);title.setText("Cobble Mobile App");title.setTextSize(24);layout.addView(title);
        status=new TextView(this); status.setText("Pair with your desktop over a trusted LAN or VPN.");layout.addView(status);
        endpoint=field("Desktop HTTPS address, e.g. https://192.168.1.20:8768",prefs.getString("endpoint",""));
        pin=field("Desktop certificate SHA-256 fingerprint",prefs.getString("pin",""));
        code=field("One-time code shown on Cobble desktop","");code.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pairingPanel=new LinearLayout(this);pairingPanel.setOrientation(LinearLayout.VERTICAL); layout.addView(pairingPanel);
        pairingPanel.addView(endpoint);pairingPanel.addView(pin);pairingPanel.addView(code);
        Button pair=button("Pair / reconnect");pairingPanel.addView(pair);
        Button settings=button("Show / hide pairing settings");layout.addView(settings);
        settings.setOnClickListener(v->pairingPanel.setVisibility(pairingPanel.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE));
        pair.setOnClickListener(v->connect(true));
        Button refresh=button("Refresh saved conversation");layout.addView(refresh);refresh.setOnClickListener(v->connect(false));
        desktop=field("Windows remote PC address",prefs.getString("rdp",""));layout.addView(desktop);
        Button view=button("Desktop view");layout.addView(view);view.setOnClickListener(v->desktopView());
        transcript=new TextView(this);transcript.setTextIsSelectable(true);
        scroll=new ScrollView(this);scroll.addView(transcript);layout.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        prompt=field("Message to receptionist","");layout.addView(prompt);
        workMode=new CheckBox(this);workMode.setText("Request team work (otherwise chat)");layout.addView(workMode);
        Button send=button("Send / retry unsent request");layout.addView(send);send.setOnClickListener(v->send());
        poll.postDelayed(refreshTask,5000);
        setContentView(layout);
        if(!prefs.getString("endpoint","").isEmpty())connect(false);
    }
    private EditText field(String hint,String value){EditText e=new EditText(this);e.setHint(hint);e.setText(value);e.setSingleLine(true);return e;}
    private Button button(String label){Button b=new Button(this);b.setText(label);return b;}
    private void report(String text){runOnUiThread(()->status.setText(text));}
    private void connect(boolean pairing){
        if(busy)return;busy=true;
        final String url=endpoint.getText().toString().trim(), thumb=pin.getText().toString().trim(), secret=code.getText().toString();
        code.setText("");
        network.execute(()->{try{
            SecureClient next=new SecureClient(url,thumb);
            if(pairing&&!secret.isEmpty())next.pair(secret);
            JSONObject result=next.history();client=next;
            prefs.edit().putString("endpoint",url).putString("pin",thumb).apply();
            display(result);runOnUiThread(()->pairingPanel.setVisibility(View.GONE));report("Paired and connected");
        }catch(Exception e){client=null;report("Connection failed: "+e.getMessage());}finally{busy=false;}});
    }
    private void send(){
        if(busy)return;
        String stored=prefs.getString("unsent_id","");
        final String message,id,kind;
        if(!stored.isEmpty()){
            id=stored;message=prefs.getString("unsent_message","");kind=prefs.getString("unsent_kind","chat");
        }else{
            message=prompt.getText().toString().trim();if(message.isEmpty())return;
            if(message.length()>3200){status.setText("Message is too long.");return;}
            id=java.util.UUID.randomUUID().toString().replace("-","");
            kind=workMode.isChecked()?"work":"chat";
            if(!prefs.edit().putString("unsent_id",id).putString("unsent_message",message).putString("unsent_kind",kind).commit()){
                status.setText("Could not save message locally.");return;
            }
            prompt.setText("");
        }
        busy=true;report("Submitting request…");
        network.execute(()->{try{
            if(client==null)throw new IllegalStateException("Connect first");
            JSONObject result=client.chat(message,id,kind);
            if(!result.getBoolean("accepted")||!id.equals(result.getString("request_id")))throw new SecurityException("Request receipt mismatch");
            prefs.edit().remove("unsent_id").remove("unsent_message").remove("unsent_kind").commit();
            display(client.history());report("Request saved on desktop; waiting for Cobble.");
        }catch(Exception e){report("Request not confirmed; press send/retry: "+e.getMessage());}finally{busy=false;}});
    }
    private void display(JSONObject data)throws JSONException{
        JSONArray rows=data.getJSONArray("messages");StringBuilder text=new StringBuilder();
        for(int i=0;i<rows.length();i++){JSONObject r=rows.getJSONObject(i);text.append(r.getString("role")).append(" [").append(r.optString("state","")).append("]: ").append(r.getString("content")).append("\n\n");}
        runOnUiThread(()->{transcript.setText(text);scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));});
    }
    private void desktopView(){
        String host=desktop.getText().toString().trim();
        // Only a simple owner-selected PC host and optional port; no injected RDP attributes or credentials.
        if(!host.matches("[A-Za-z0-9][A-Za-z0-9.-]{0,252}(:[0-9]{1,5})?")){status.setText("Enter a PC hostname or IPv4 address.");return;}
        if(host.contains(":")){int port=Integer.parseInt(host.substring(host.lastIndexOf(':')+1));if(port<1||port>65535){status.setText("Invalid PC port");return;}}
        prefs.edit().putString("rdp",host).apply();
        Intent intent=new Intent(Intent.ACTION_VIEW,Uri.parse("rdp://full%20address=s:"+host+"&authentication%20level=i:1"));
        intent.setPackage("com.microsoft.rdc.androidx");
        try{startActivity(intent);}catch(ActivityNotFoundException e){status.setText("Install Microsoft's Windows App for Android, then set up your Windows PC connection. Keyboard toggle is in its connection bar.");}
    }
    @Override protected void onDestroy(){poll.removeCallbacks(refreshTask);network.shutdownNow();super.onDestroy();}
}
