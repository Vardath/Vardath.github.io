"""Stage a single APK embedding the official FreeRDP Android session UI.
Only modifies a disposable checkout at the immutable reviewed release revision.
No Windows control server, no credential interception and no certificate bypass.
"""
from pathlib import Path
import shutil,sys,subprocess,re,os,xml.etree.ElementTree as ET
REV='61927fa6a2a2176434cf9135bb70a0081da05e48'
root=Path(sys.argv[1]).resolve();mobile=Path(sys.argv[2]).resolve()
fixture=(sys.argv[3:]==['--owned-ci-xrdp-fixture'])
if sys.argv[3:] and (not fixture or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('COBBLE_OWNED_RDP_FIXTURE')!='1'):
    raise SystemExit('TLS-only fixture is available exclusively to the owned CI test build')
app_id='org.vardath.cobblemobile.fixture' if fixture else 'org.vardath.cobblemobile'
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
replace(app/'build.gradle','applicationId "com.freerdp.afreerdp"','applicationId "'+app_id+'"')
# MainActivity directly calls AppDatabase (which extends RoomDatabase); the
# library's implementation dependency is not visible on the app compile path.
replace(app/'build.gradle', "    implementation project(':freeRDPCore')",
        "    implementation project(':freeRDPCore')\n    implementation 'androidx.room:room-runtime:2.8.4'")

java=app/'src/main/java/org/vardath/cobblemobile';java.mkdir(parents=True,exist_ok=True)
source=mobile/'app/src/main/java/org/vardath/cobblemobile'
for name in ('SecureClient.java','MainActivity.java','MobileFiles.java'):shutil.copyfile(source/name,java/name)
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
        final SecureClient sessionClient=client;
        if(sessionClient==null)return;
        android.app.KeyguardManager lock=(android.app.KeyguardManager)getSystemService(KEYGUARD_SERVICE);
        if(lock==null||!lock.isDeviceSecure()||lock.isDeviceLocked()){report("Unlock your protected phone first.");return;}
        network.execute(()->{try{
            final String epoch=sessionClient.viewerEpoch(); // Fresh signed physical-pairing epoch.
            runOnUiThread(()->{
                android.app.KeyguardManager current=(android.app.KeyguardManager)getSystemService(KEYGUARD_SERVICE);
                if(client!=sessionClient||current==null||!current.isDeviceSecure()||current.isDeviceLocked()){
                    report("Desktop connection was not authorised.");return;
                }
                prefs.edit().putLong("viewer_bookmark",bookmark).apply();
                Intent view=new Intent(this,com.freerdp.freerdpcore.presentation.SessionActivity.class);
                view.putExtra(com.freerdp.freerdpcore.presentation.SessionActivity.PARAM_CONNECTION_REFERENCE,
                    com.freerdp.freerdpcore.domain.ConnectionReference.getBookmarkReference(bookmark));
                view.putExtra(com.freerdp.freerdpcore.security.CobbleViewerLease.EXTRA,
                    com.freerdp.freerdpcore.security.CobbleViewerLease.issue(()->epoch.equals(sessionClient.viewerEpoch())));
                startActivity(view);
            });
        }catch(Exception e){report("Desktop session is not authorised or unavailable.");}});
    }
'''+s[end:]
anchor='prefs=getSharedPreferences("paired",MODE_PRIVATE);'
if s.count(anchor)!=1:raise ValueError('Unexpected Cobble pairing preferences anchor')
s=s.replace(anchor,anchor+'\n        getSharedPreferences("TEMP",MODE_PRIVATE).edit().remove("bookmark.password").remove("bookmark.gateway_password").commit();')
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
        ap.set(a+'label','Cobble Mobile CI TLS Fixture' if fixture else 'Cobble Mobile App')
        own=ET.SubElement(ap,'activity',{a+'name':'org.vardath.cobblemobile.MainActivity',a+'exported':'true',a+'theme':'@android:style/Theme.Material.NoActionBar',a+'windowSoftInputMode':'adjustResize',a+'launchMode':'singleTop'})
        intent=ET.SubElement(own,'intent-filter')
        ET.SubElement(intent,'action',{a+'name':'android.intent.action.MAIN'})
        ET.SubElement(intent,'category',{a+'name':'android.intent.category.LAUNCHER'})
        for action in ('SEND','SEND_MULTIPLE'):
            share=ET.SubElement(own,'intent-filter')
            ET.SubElement(share,'action',{a+'name':'android.intent.action.'+action})
            ET.SubElement(share,'category',{a+'name':'android.intent.category.DEFAULT'})
            # Use the standalone app's reviewed share MIME declarations so
            # mixed-type Android Sharesheet support cannot diverge in the
            # generated production/fixture APK. MobileFiles still validates
            # each URI and consent precedes private staging.
            source_manifest=ET.parse(mobile/'app/src/main/AndroidManifest.xml').getroot()
            definitions=[f for f in source_manifest.findall('./application/activity/intent-filter')
                if any(x.get(a+'name')=='android.intent.action.'+action for x in f.findall('action'))]
            if len(definitions)!=1:raise ValueError('Unexpected standalone share action declaration')
            mimes=[x.get(a+'mimeType') for x in definitions[0].findall('data')]
            if not mimes or any(not mime for mime in mimes):raise ValueError('Missing standalone share MIME data')
            for mime in mimes:ET.SubElement(share,'data',{a+'mimeType':mime})
    tree.write(manifest,encoding='utf-8',xml_declaration=True)
# Cert bypass is deliberately disabled even if an upstream preference is toggled.
presentation=core/'src/main/java/com/freerdp/freerdpcore/presentation'
service=core/'src/main/java/com/freerdp/freerdpcore/services'
lib=service/'LibFreeRDP.java'
# Pure Java scope policy is independently testable with the host JDK.
lease=core/'src/main/java/com/freerdp/freerdpcore/security/CobbleViewerLease.java'
lease.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile(mobile/'embedded/CobbleViewerLease.java',lease)
policy=core/'src/main/java/com/freerdp/freerdpcore/security/CobbleRdpPolicy.java'
policy.parent.mkdir(parents=True,exist_ok=True)
policy.write_text((mobile/'embedded/CobbleRdpPolicy.java').read_text('utf-8').replace(
    'private static final boolean OWNED_CI_FIXTURE = false;', 'private static final boolean OWNED_CI_FIXTURE = '+('true' if fixture else 'false')+';'),'utf-8')
# The pinned native default is minimum TLS1.2 and no maximum. Do not use
# /tls:enforce, which sets BOTH min and max in this release.
native_settings=(root/'libfreerdp/core/settings.c').read_text('utf-8')
native_tls=(root/'libfreerdp/crypto/tls.c').read_text('utf-8')
assert 'freerdp_settings_set_uint16(settings, FreeRDP_TLSMinVersion, TLS1_2_VERSION)' in native_settings
assert 'freerdp_settings_set_uint16(settings, FreeRDP_TLSMaxVersion, 0)' in native_settings
assert 'freerdp_settings_set_bool(settings, FreeRDP_AutoReconnectionEnabled, FALSE)' in native_settings
assert 'SSL_CTX_set_min_proto_version(tls->ctx, version)' in native_tls
assert 'SSL_CTX_set_max_proto_version(tls->ctx, version)' in native_tls
def replace_span(path,start,end,replacement):
    body=path.read_text('utf-8')
    if body.count(start)!=1 or body.count(end)!=1:raise ValueError('Unexpected upstream span: '+str(path))
    a=body.index(start);b=body.index(end)
    if b<=a:raise ValueError('Reversed upstream span: '+str(path))
    path.write_text(body[:a]+replacement+body[b:],'utf-8')

# Native argument boundary: a second check independent of the launcher UI.
replace(lib,'\t\tString hostname = bookmark.getHostname();','''\t\tString hostname = bookmark.getHostname();
        android.content.SharedPreferences paired=context.getSharedPreferences("paired",Context.MODE_PRIVATE);
        android.app.KeyguardManager keyguard=(android.app.KeyguardManager)context.getSystemService(Context.KEYGUARD_SERVICE);
        if(keyguard==null||!keyguard.isDeviceSecure()||keyguard.isDeviceLocked()){
            android.util.Log.w("CobbleRdpPolicy","RDP rejected: protected phone is locked or not secured");return false;
        }
        if(!com.freerdp.freerdpcore.security.CobbleRdpPolicy.allowsEndpoint(
                paired.getString("endpoint",""),paired.getString("rdp",""),hostname,port)){
            android.util.Log.w("CobbleRdpPolicy","RDP rejected: paired endpoint mismatch");return false;
        }
        if(bookmark.getEnableGatewaySettings()||advanced.getConsoleMode()||advanced.getVmConnectMode()
                ||!advanced.getRemoteProgram().isEmpty()||!advanced.getAlternateShell().isEmpty()
                ||!advanced.getWorkDir().isEmpty()||!advanced.getLoadBalanceInfo().isEmpty()){
            android.util.Log.w("CobbleRdpPolicy","RDP rejected: unsupported gateway or shell override");return false;
        }''')
replace_span(lib,'\t\tfinal int level = advanced.getTlsSecLevel();','\t\targ = bookmark.getUsername();',
    '\t\t// Keep pinned FreeRDP TLS >=1.2 defaults; negotiate modern TLS normally.\n\t\targs.add("/tls:seclevel:2");\n\n')
replace_span(lib,'\t\tif (advanced.getConsoleMode())','\t\targs.add("/network:auto");',
    '\t\targs.add(com.freerdp.freerdpcore.security.CobbleRdpPolicy.securityArgument());\n\n')
replace_span(lib,'\t\tif (!advanced.getRemoteProgram().isEmpty())','\t\targs.add(addFlag("async-channels", debug.getAsyncChannel()));',
    '\t\t// Normal full desktop only; no alternate executable or shell.\n\n')
replace_span(lib,'\t\tString info = advanced.getLoadBalanceInfo();','\t\targs.add(addFlag("clipboard", advanced.getRedirectClipboard()));',
    '\t\t// No load-balancing override.\n')
replace_span(lib,'\t\tif (advanced.getRedirectPrinter())','\t\t/* 0 ... local',
    '\t\t// No printer or gateway redirection.\n\n')
replace_span(lib,'\t\tif (advanced.getRedirectMicrophone())','\t\targs.add("/kbd:unicode:on");',
    '\t\t// No microphone/camera or automatic reconnect bypassing fresh Cobble authorisation.\n\n')
replace_span(lib,'\tpublic static boolean setConnectionInfo(Context context, long inst, Uri openUri)','\tpublic static boolean updateGraphics',
    '\tpublic static boolean setConnectionInfo(Context context, long inst, Uri openUri)\n\t{\n\t\treturn false; // No URI-controlled native arguments.\n\t}\n\n')
replace(lib,'args.add("/log-level:" + debug.getDebugLevel());','args.add("/log-level:WARN");')
replace(lib,'\t\tif (ApplicationSettingsActivity.getAcceptAllCertificates(context))\n\t\t{\n\t\t\targs.add("/cert:ignore");\n\t\t}','\t\t// Cobble: no ignore-certificate mode.')
replace(lib,'\t\tif (advanced.getRedirectSDCard())\n\t\t{\n\t\t\tString path = android.os.Environment.getExternalStorageDirectory().getPath();\n\t\t\targs.add("/drive:sdcard," + path);\n\t\t}','\t\t// Cobble: no local drive redirection.')
replace(lib,'args.add(addFlag("clipboard", advanced.getRedirectClipboard()));','args.add(addFlag("clipboard", false));')
replace(core/'src/main/AndroidManifest.xml','com.freerdp.freerdpcore.clipboard',app_id+'.clipboard')
replace(core/'src/main/java/com/freerdp/freerdpcore/utils/ClipboardImageProvider.java','com.freerdp.freerdpcore.clipboard',app_id+'.clipboard')
session=presentation/'SessionActivity.java'
replace(session,'\tprivate SessionState session;', '''\tprivate SessionState session;
\tprivate com.freerdp.freerdpcore.security.CobbleViewerLease cobbleLease;
\tprivate void cobbleDenyViewer()
\t{
\t\tconnectCancelledByUser=true;
\t\tif(cobbleLease!=null)cobbleLease.close();
\t\tif(session!=null)
\t\t{
\t\t\tif(connectThread!=null&&connectThread.isAlive())LibFreeRDP.cancelConnection(session.getInstance());
\t\t\tLibFreeRDP.disconnect(session.getInstance());
\t\t}
\t\tfinish();
\t}''')
replace(session,'\t\tsuper.onCreate(savedInstanceState);', '''\t\tsuper.onCreate(savedInstanceState);
\t\tcobbleLease=com.freerdp.freerdpcore.security.CobbleViewerLease.consume(
\t\t    getIntent().getStringExtra(com.freerdp.freerdpcore.security.CobbleViewerLease.EXTRA),this,this::cobbleDenyViewer);''')
replace(session,'\t\t\t\t\t    processIntent(getIntent());', '''\t\t\t\t\t    if(cobbleLease==null||!cobbleLease.valid()){cobbleDenyViewer();return;}
\t\t\t\t\t    processIntent(getIntent());''')
replace(session,'\t\tactiveSession = this;', '''\t\tif(cobbleLease==null||!cobbleLease.valid()){cobbleDenyViewer();return;}
\t\tactiveSession = this;''')
replace(session,'\t\tLog.v(TAG, "Session.onStop");', '''\t\tLog.v(TAG, "Session.onStop");
\t\tif(cobbleLease!=null)cobbleLease.close();''')
replace(session,'\t\tLog.v(TAG, "Session.onDestroy");', '''\t\tLog.v(TAG, "Session.onDestroy");
\t\tif(cobbleLease!=null)cobbleLease.close();''')
replace(session,'\t\tsession.setUIEventListener(this);\n\n\t\tsessionViewModel.register(session.getInstance());', '''\t\tif(cobbleLease==null||!cobbleLease.valid()){cobbleDenyViewer();return;}
\t\tsession.setUIEventListener(this);
\t\tsessionViewModel.register(session.getInstance());''')
replace(session,'\t\tif (session != null)\n\t\t\tLibFreeRDP.setForeground(session.getInstance(), false);', '''\t\tif (session != null)\n\t\t{\n\t\t\tLibFreeRDP.setForeground(session.getInstance(), false);\n\t\t\tLibFreeRDP.disconnect(session.getInstance());\n\t\t\tfinish(); // Reopen through fresh Cobble authorisation after backgrounding/lock.\n\t\t}''')
replace(session,'\t\tif (ApplicationSettingsActivity.getAcceptAllCertificates(this))\n\t\t\treturn 0;','\t\t// Cobble: certificate validation is always enforced.',count=2)
replace(session,'return dialogs.verifyChangedCertificate(host, port, subject, issuer, fingerprint, flags);','return 0; // Changed server identity is rejected; reset trust locally after verification.')
# Verify the effective native security settings after parsing, not merely Java flags.
jni=core/'src/main/cpp/android_freerdp.c'
replace(jni,'\tif (!argv)\n\t\treturn JNI_TRUE;','\tif (!argv)\n\t\treturn JNI_FALSE;')
replace(jni,'''\tstatus =
\t    freerdp_client_settings_parse_command_line(inst->context->settings, count, argv, FALSE);''',
'''\tstatus =
\t    freerdp_client_settings_parse_command_line(inst->context->settings, count, argv, FALSE);
    if (status == 0)
    {
        rdpSettings* settings=inst->context->settings;
        /* Pinned default TLS min version 0x0303 = TLS 1.2; max 0 = negotiate higher. */
        if (freerdp_settings_get_bool(settings, FreeRDP_RdpSecurity) ||
            freerdp_settings_get_bool(settings, FreeRDP_UseRdpSecurityLayer) ||
            freerdp_settings_get_bool(settings, FreeRDP_IgnoreCertificate) ||
            freerdp_settings_get_bool(settings, FreeRDP_GatewayEnabled) ||
            freerdp_settings_get_bool(settings, FreeRDP_RemoteApplicationMode) ||
            !freerdp_settings_get_bool(settings, FreeRDP_Authentication) ||
            freerdp_settings_get_uint16(settings, FreeRDP_TLSMinVersion) != 0x0303 ||
            freerdp_settings_get_uint16(settings, FreeRDP_TLSMaxVersion) != 0 ||
            freerdp_settings_get_bool(settings, FreeRDP_AutoReconnectionEnabled) ||
            !freerdp_settings_get_bool(settings, '''+('FreeRDP_TlsSecurity' if fixture else 'FreeRDP_NlaSecurity')+''') ||
            freerdp_settings_get_bool(settings, '''+('FreeRDP_NlaSecurity' if fixture else 'FreeRDP_TlsSecurity')+'''))
        {
            WLog_WARN(TAG, "CobbleRdpPolicy rejected effective settings: rdp=%d legacy=%d ignoreCert=%d gateway=%d remoteApp=%d auth=%d tlsMin=0x%x tlsMax=0x%x autoReconnect=%d tls=%d nla=%d",
                (int)freerdp_settings_get_bool(settings, FreeRDP_RdpSecurity),
                (int)freerdp_settings_get_bool(settings, FreeRDP_UseRdpSecurityLayer),
                (int)freerdp_settings_get_bool(settings, FreeRDP_IgnoreCertificate),
                (int)freerdp_settings_get_bool(settings, FreeRDP_GatewayEnabled),
                (int)freerdp_settings_get_bool(settings, FreeRDP_RemoteApplicationMode),
                (int)freerdp_settings_get_bool(settings, FreeRDP_Authentication),
                (unsigned int)freerdp_settings_get_uint16(settings, FreeRDP_TLSMinVersion),
                (unsigned int)freerdp_settings_get_uint16(settings, FreeRDP_TLSMaxVersion),
                (int)freerdp_settings_get_bool(settings, FreeRDP_AutoReconnectionEnabled),
                (int)freerdp_settings_get_bool(settings, FreeRDP_TlsSecurity),
                (int)freerdp_settings_get_bool(settings, FreeRDP_NlaSecurity));
            status = 1;
        }
    }
    else
        WLog_WARN(TAG, "CobbleRdpPolicy native argument parser rejected settings (%d)", status);''')
# Upstream encrypted bookmark storage is appropriate, but its editor writes
# password into plaintext TEMP preferences. Keep optional password in the
# editor ViewModel only and persist directly into SQLCipher on explicit Save.
bookmark=core/'src/main/java/com/freerdp/freerdpcore/domain/BookmarkBase.java'
replace(bookmark,'\t\teditor.putString(keyPassword, password);','\t\teditor.remove(keyPassword);')
replace(bookmark,'\t\teditor.putString(keyGatewayPassword, gatewaySettings.getPassword());','\t\teditor.remove(keyGatewayPassword);')
replace(bookmark,'\t\tpassword = sharedPrefs.getString(keyPassword, "");','\t\t// Preserve encrypted existing password; never load from editor preferences.')
replace(bookmark,'\t\tgatewaySettings.setPassword(sharedPrefs.getString(keyGatewayPassword, ""));','\t\tgatewaySettings.setPassword(""); // Gateway is unsupported.')
editor=presentation/'BookmarkActivity.java'
vm=presentation/'BookmarkViewModel.java'
replace(vm,'\tprivate boolean settingsChanged = false;', '''\t// Null means leave existing encrypted password unchanged. Empty means clear.
    private volatile String pendingPassword = null;
    public void setPendingPassword(String password){pendingPassword=password;setSettingsChanged(true);}
    private boolean settingsChanged = false;''')
replace(vm,'\t\t\tbookmark.readFromSharedPreferences(prefs);','''\t\t\tbookmark.readFromSharedPreferences(prefs);
            String password=pendingPassword;
            if(password!=null)bookmark.setPassword(password);
            pendingPassword=null;''')
replace(vm,'\t\texecutor.shutdown(); // Clean up threads when ViewModel dies','\t\tpendingPassword=null;\n\t\texecutor.shutdown(); // Clean up threads when ViewModel dies')
replace_span(editor,'\t\t\tPreference passwordPref = findPreference("bookmark.password");','\n\t\t}\n\t}\n\n\t// -------------------------------------------------------------------------\n\n\tpublic static class ScreenFragment', '''\t\t\tPreference passwordPref=findPreference("bookmark.password");
            if(passwordPref!=null){
                passwordPref.setPersistent(false);
                passwordPref.setTitle("Remember Windows password (optional)");
                passwordPref.setSummary("Windows authentication remains required. Optional password is stored only in encrypted bookmark when saved.");
                BookmarkViewModel model=new ViewModelProvider(requireActivity()).get(BookmarkViewModel.class);
                passwordPref.setOnPreferenceClickListener(pref->{
                    android.widget.EditText input=new android.widget.EditText(requireContext());
                    input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);
                    input.setSaveEnabled(false);
                    input.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO);
                    AlertDialog dialog=new AlertDialog.Builder(requireContext())
                        .setTitle("Remember Windows password in encrypted bookmark")
                        .setView(input)
                        .setPositiveButton("Remember on Save",(d,w)->{
                            model.setPendingPassword(input.getText().toString());
                            passwordPref.setSummary("Password will be stored in encrypted bookmark on explicit Save.");
                        })
                        .setNeutralButton("Clear saved password",(d,w)->{
                            model.setPendingPassword("");
                            passwordPref.setSummary("Saved password will be cleared on explicit Save.");
                        })
                        .setNegativeButton("Cancel",null).create();
                    dialog.setOnDismissListener(d->input.setText(""));
                    dialog.show();
                    return true;
                });
            }''')
credentials=core/'src/main/res/xml/credentials_settings.xml'
replace(credentials,'''        <EditTextPreference
            android:inputType="textPassword"
            android:singleLine="true"
            android:key="bookmark.password"
            android:title="@string/settings_password" />''','''        <Preference
            android:key="bookmark.password"
            android:persistent="false"
            android:title="@string/settings_password" />''')
replace(editor,'\t\tsuper.onCreate(savedInstanceState);','''\t\tsuper.onCreate(savedInstanceState);
        getSharedPreferences(PREFS_NAME,MODE_PRIVATE).edit().remove("bookmark.password").remove("bookmark.gateway_password").commit();''')
replace(editor,'\t\tsuper.onDestroy();','''\t\tsuper.onDestroy();
        getSharedPreferences(PREFS_NAME,MODE_PRIVATE).edit().remove("bookmark.password").remove("bookmark.gateway_password").commit();''')
# The ordinary authentication dialog is transient, not a saved form.
dialogs=presentation/'SessionDialogs.java'
replace(dialogs,'((EditText)userCredView.findViewById(R.id.editTextPassword)).setText(password);','''EditText passwordInput=(EditText)userCredView.findViewById(R.id.editTextPassword);
        passwordInput.setSaveEnabled(false);
        passwordInput.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO);
        passwordInput.setText(password);''')
replace(dialogs,'''\t\tpassword.append(
\t\t    ((EditText)userCredView.findViewById(R.id.editTextPassword)).getText().toString());''','''        if(callbackDialogResult)password.append(passwordInput.getText().toString());
        mainHandler.post(()->passwordInput.setText(""));''')
# Remove unsupported advanced and debug settings from reachable bookmark UI.
settings=core/'src/main/res/xml/bookmark_settings.xml'
replace(settings,'''        <Preference
            android:key="bookmark.advanced"
            android:title="@string/settings_advanced"
            app:fragment="com.freerdp.freerdpcore.presentation.BookmarkActivity$AdvancedFragment" />

        <Preference
            android:key="bookmark.debug"
            android:title="@string/settings_debug"
            app:fragment="com.freerdp.freerdpcore.presentation.BookmarkActivity$DebugFragment" />''','')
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
