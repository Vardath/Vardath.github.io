"""Stage a single APK embedding the official FreeRDP Android session UI.
Only modifies a disposable checkout at the immutable reviewed release revision.
No Windows control server, no credential interception and no certificate bypass.
"""
from pathlib import Path
import shutil,sys,subprocess,re,xml.etree.ElementTree as ET
REV='61927fa6a2a2176434cf9135bb70a0081da05e48'
root=Path(sys.argv[1]).resolve();mobile=Path(sys.argv[2]).resolve()
if subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()!=REV:
    raise SystemExit('Unexpected upstream revision')
studio=root/'client/Android/Studio';app=studio/'aFreeRDP';core=studio/'freeRDPCore'
def replace(path,old,new,count=1):
    s=path.read_text('utf-8')
    if s.count(old)!=count:raise ValueError(f'Unexpected upstream anchor in {path}: {s.count(old)}')
    path.write_text(s.replace(old,new),'utf-8')
# Resolve Android build artifacts from their canonical Google Maven source
# first; Maven Central was returning HTTP 429 even for the Google-only AGP.
replace(studio/'build.gradle', '''        mavenCentral()
        google()
        maven {
            url 'https://maven.google.com'
        }''', '''        google()
        mavenCentral()''',count=2)
# Our immutable build provides explicit versionName/versionCode. Do not load
# the upstream git-version plugin solely to compute unused fallback versions.
replace(studio/'build.gradle', '''plugins {
    id 'com.gladed.androidgitversion' version '0.4.14'
}

androidGitVersion {
    abis = ['armeabi':1, 'armeabi-v7a':2, 'arm64-v8a':3, "riscv64":4, 'mips':5, 'mips64':6, 'x86':8, 'x86_64':9 ]
    prefix ''
    codeFormat 'MMNNPPRA'
}
''', '')
replace(app/'build.gradle', '''        if (versionName.isEmpty())
          versionName = androidGitVersion.name()''', '''        if (versionName.isEmpty())
          throw new GradleException('Cobble requires explicit VERSION_NAME')''')
replace(app/'build.gradle', '''        if (versionCode <= 0)
          versionCode = androidGitVersion.code()''', '''        if (versionCode <= 0)
          throw new GradleException('Cobble requires positive VERSION_CODE')''')
replace(app/'build.gradle','applicationId "com.freerdp.afreerdp"','applicationId "org.vardath.cobblemobile"')
# MainActivity directly calls AppDatabase (which extends RoomDatabase); the
# library's implementation dependency is not visible on the app compile path.
replace(app/'build.gradle', "    implementation project(':freeRDPCore')",
        "    implementation project(':freeRDPCore')\n    implementation 'androidx.room:room-runtime:2.8.4'")

java=app/'src/main/java/org/vardath/cobblemobile';java.mkdir(parents=True,exist_ok=True)
source=mobile/'app/src/main/java/org/vardath/cobblemobile'
for name in ('SecureClient.java','MainActivity.java'):shutil.copyfile(source/name,java/name)
main=java/'MainActivity.java';s=main.read_text('utf-8')
start=s.index('    private void desktopView(){');end=s.index('    @Override protected void onDestroy()',start)
s=s[:start]+'''    private void desktopView(){
        if(client==null||busy){status.setText("Connect to your paired PC first.");return;}
        android.app.KeyguardManager lock=(android.app.KeyguardManager)getSystemService(KEYGUARD_SERVICE);
        if(lock==null||!lock.isDeviceSecure()||lock.isDeviceLocked()){
            status.setText("Unlock a securely protected phone to view your desktop.");return;
        }
        String raw=desktop.getText().toString().trim();
        final String host;
        final int port;
        try{
            String paired=new java.net.URL(prefs.getString("endpoint","")).getHost();
            if(!paired.matches("[0-9.]+"))throw new SecurityException("Use the paired private IPv4 address");
            if(raw.isEmpty())raw=paired;
            if(!raw.matches("[0-9.]+(:[0-9]{1,5})?"))throw new SecurityException("Use the paired PC address, optionally with an RDP port");
            int colon=raw.indexOf(':');
            host=colon<0?raw:raw.substring(0,colon);
            port=colon<0?3389:Integer.parseInt(raw.substring(colon+1));
            if(!host.equals(paired)||port<1||port>65535)throw new SecurityException("Desktop viewer must use the paired PC");
        }catch(Exception e){report(e.getMessage());return;}
        prefs.edit().putString("rdp",host+":"+port).apply();
        busy=true;
        network.execute(()->{try{
            client.history(); // signed check; revoked pair cannot open another session
            com.freerdp.freerdpcore.services.ManualBookmarkGateway gateway=
                new com.freerdp.freerdpcore.services.ManualBookmarkGateway(
                    com.freerdp.freerdpcore.data.AppDatabase.getInstance(getApplication()).bookmarkDao());
            java.util.ArrayList<com.freerdp.freerdpcore.domain.BookmarkBase> matches=new java.util.ArrayList<>();
            for(com.freerdp.freerdpcore.domain.BookmarkBase b:gateway.findAll()){
                if(host.equals(b.getHostname())&&port==b.getPort())matches.add(b);
            }
            runOnUiThread(()->{
                if(matches.isEmpty()){
                    new android.app.AlertDialog.Builder(this).setTitle("Set up Windows desktop once")
                      .setMessage("Create a connection for "+host+":"+port+" in the built-in bookmark editor, then save it and open Desktop View again. Authenticate normally with your Windows account, and verify the server certificate. The phone does not bypass Windows administrator credentials.")
                      .setPositiveButton("Connection settings",(d,w)->startActivity(new Intent(this,com.freerdp.freerdpcore.presentation.BookmarkActivity.class)))
                      .setNegativeButton("Cancel",null).show();
                    return;
                }
                long saved=prefs.getLong("viewer_bookmark",-1);
                for(com.freerdp.freerdpcore.domain.BookmarkBase b:matches)
                    if(b.getId()==saved){launchViewer(saved);return;}
                if(matches.size()==1){launchViewer(matches.get(0).getId());return;}
                String[] labels=new String[matches.size()];
                for(int i=0;i<labels.length;i++)labels[i]=matches.get(i).getLabel();
                new android.app.AlertDialog.Builder(this).setTitle("Select your saved Windows connection")
                    .setItems(labels,(d,which)->launchViewer(matches.get(which).getId())).setNegativeButton("Cancel",null).show();
            });
        }catch(Exception e){report("Desktop session not authorised or unavailable: "+e.getMessage());}finally{busy=false;}});
    }
    private void launchViewer(long bookmark){
        prefs.edit().putLong("viewer_bookmark",bookmark).apply();
        Intent view=new Intent(this,com.freerdp.freerdpcore.presentation.SessionActivity.class);
        view.putExtra(com.freerdp.freerdpcore.presentation.SessionActivity.PARAM_CONNECTION_REFERENCE,
            com.freerdp.freerdpcore.domain.ConnectionReference.getBookmarkReference(bookmark));
        startActivity(view);
    }
'''+s[end:]
main.write_text(s,'utf-8')
# Make the chat screen the only exported entry, and retain upstream internal
# session/bookmark UI and GlobalApp initialization. Disable all accessibility
# interception, unnecessary camera/mic/file access, and external URI entry.
ns='http://schemas.android.com/apk/res/android';ET.register_namespace('android',ns)
a='{'+ns+'}'
for manifest in (app/'src/main/AndroidManifest.xml',core/'src/main/AndroidManifest.xml'):
    tree=ET.parse(manifest);r=tree.getroot();ap=r.find('application')
    if ap is None:raise ValueError('Missing upstream application')
    ap.set(a+'allowBackup','false');ap.set(a+'usesCleartextTraffic','false')
    for component in list(ap):
        if component.tag in ('activity','activity-alias','service'):
            component.set(a+'exported','false')
            for intent in component.findall('intent-filter'):component.remove(intent)
        if component.tag=='service' and component.get(a+'name','').endswith('KeyboardAccessibilityService'):
            ap.remove(component)
    for perm in list(r):
        if perm.tag=='uses-permission' and perm.get(a+'name','') in ('android.permission.CAMERA','android.permission.RECORD_AUDIO','android.permission.READ_EXTERNAL_STORAGE','android.permission.WRITE_EXTERNAL_STORAGE'):
            r.remove(perm)
    if manifest.parent.parent.parent==app:
        ap.set(a+'label','Cobble Mobile App')
        own=ET.SubElement(ap,'activity',{a+'name':'org.vardath.cobblemobile.MainActivity',a+'exported':'true',a+'theme':'@android:style/Theme.Material.NoActionBar',a+'windowSoftInputMode':'adjustResize'})
        intent=ET.SubElement(own,'intent-filter')
        ET.SubElement(intent,'action',{a+'name':'android.intent.action.MAIN'})
        ET.SubElement(intent,'category',{a+'name':'android.intent.category.LAUNCHER'})
    tree.write(manifest,encoding='utf-8',xml_declaration=True)
# Cert bypass is deliberately disabled even if an upstream preference is toggled.
presentation=core/'src/main/java/com/freerdp/freerdpcore/presentation'
service=core/'src/main/java/com/freerdp/freerdpcore/services'
lib=service/'LibFreeRDP.java'
replace(lib,'\t\tif (ApplicationSettingsActivity.getAcceptAllCertificates(context))\n\t\t{\n\t\t\targs.add("/cert:ignore");\n\t\t}','\t\t// Cobble: no ignore-certificate mode.')
replace(lib,'\t\tif (advanced.getRedirectSDCard())\n\t\t{\n\t\t\tString path = android.os.Environment.getExternalStorageDirectory().getPath();\n\t\t\targs.add("/drive:sdcard," + path);\n\t\t}','\t\t// Cobble: no local drive redirection.')
replace(lib,'args.add(addFlag("clipboard", advanced.getRedirectClipboard()));','args.add(addFlag("clipboard", false));')
replace(core/'src/main/AndroidManifest.xml','com.freerdp.freerdpcore.clipboard','org.vardath.cobblemobile.clipboard')
replace(core/'src/main/java/com/freerdp/freerdpcore/utils/ClipboardImageProvider.java','com.freerdp.freerdpcore.clipboard','org.vardath.cobblemobile.clipboard')
session=presentation/'SessionActivity.java'
replace(session,'\t\tif (ApplicationSettingsActivity.getAcceptAllCertificates(this))\n\t\t\treturn 0;','\t\t// Cobble: certificate validation is always enforced.',count=2)
replace(session,'return dialogs.verifyChangedCertificate(host, port, subject, issuer, fingerprint, flags);','return 0; // Changed server identity is rejected; reset trust locally after verification.')
# Focus-bound keyboard: reject key-down and Unicode text when not focused.
# Release events remain allowed so modifiers cannot get stuck on focus loss.
keys=presentation/'SessionInputManager.java'
replace(keys,'public boolean onAndroidKeyEvent(KeyEvent event)\n\t{\n\t\tif (instance == 0)','public boolean onAndroidKeyEvent(KeyEvent event)\n\t{\n\t\tif (instance == 0 || (event.getAction() != KeyEvent.ACTION_UP && (!(context instanceof android.app.Activity) || !((android.app.Activity) context).hasWindowFocus())))')
replace(keys,'processVirtualKey(int virtualKeyCode, boolean down)\n\t{\n\t\tif (instance == 0)','processVirtualKey(int virtualKeyCode, boolean down)\n\t{\n\t\tif (instance == 0 || (down && (!(context instanceof android.app.Activity) || !((android.app.Activity) context).hasWindowFocus())))')
for method in ('processUnicodeKey(int unicodeKey)','processKeyAsUnicode(int virtualKeyCode, int unicodeKey, int modmask)'):
    replace(keys,method+'\n\t{\n\t\tif (instance == 0)',method+'\n\t{\n\t\tif (instance == 0 || (!(context instanceof android.app.Activity) || !((android.app.Activity) context).hasWindowFocus()))')
replace(session,'\t\tsuper.onWindowFocusChanged(hasFocus);\n\t\tif (hasFocus)','\t\tsuper.onWindowFocusChanged(hasFocus);\n\t\tif (!hasFocus && inputManager != null) inputManager.hideKeyboards();\n\t\tif (hasFocus)')
# Review known upstream code path for explicit keyboard UI rather than inventing
# protocol input. Existing keyboard is gone by default and toolbar toggles it.
assert 'inputManager.toggleKeyboard();' in session.read_text('utf-8')
assert 'R.id.floating_toolbar_sys_keyboard, listener::onToggleKeyboard' in (presentation/'FloatingToolbar.java').read_text('utf-8')
# Preserve the upstream license and visible corresponding-source notice with the APK.
assets=app/'src/main/assets';assets.mkdir(parents=True,exist_ok=True)
shutil.copyfile(root/'LICENSE',assets/'FreeRDP-Apache-2.0.txt')
(assets/'Cobble-Mobile-Open-Source-Notices.txt').write_text(
    'FreeRDP 3.35.0: native implementation Apache-2.0; Android GUI MPL-2.0.\n'
    'Upstream exact source: https://github.com/FreeRDP/FreeRDP/tree/'+REV+'\n'
    'MPL-2.0 terms: https://www.mozilla.org/MPL/2.0/\n'
    'Cobble changes: internal launcher, paired-host selection, certificates, input focus and reduced redirection permissions.\n'
    'Corresponding modified source must accompany any distributed APK or be available from its distributor.\n',
    encoding='utf-8')
print('Embedded viewer overlay prepared from exact FreeRDP commit',REV)
