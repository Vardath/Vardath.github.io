using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Trusted fixture-only application host: model-authored app HTML/JS owns the
// controls and their behavior. Verify actual WebView2 navigation/media state,
// not self-reported model assertions. No network, defaults, user profiles or
// non-fixture files are exposed to this generated code.
static class Program {
    const string AppOrigin = "https://fixture-app.invalid/";
    const string SiteOrigin = "https://fixture-sites.invalid/";
    static int result = 1;
    [STAThread] static int Main(string[] args) {
        if (args.Length != 4 || args[0] != "--owned-test" ||
            (args[1] != "browser" && args[1] != "player")) return 2;
        string fixture=Path.GetFullPath(args[2]), profile=Path.GetFullPath(args[3]);
        string? runner=Environment.GetEnvironmentVariable("RUNNER_TEMP");
        if (runner is null || Environment.GetEnvironmentVariable("GITHUB_ACTIONS")!="true") return 2;
        runner=Path.GetFullPath(runner)+Path.DirectorySeparatorChar;
        if (!fixture.StartsWith(runner,StringComparison.OrdinalIgnoreCase) ||
            !profile.StartsWith(runner,StringComparison.OrdinalIgnoreCase) || Directory.Exists(profile)) return 2;
        ApplicationConfiguration.Initialize();
        using var form = new Form { Text="Cobble generated "+args[1], Width=900, Height=720 };
        using var app = new WebView2 { Dock=DockStyle.Fill };
        using var page = new WebView2 { Dock=DockStyle.Fill };
        if (args[1]=="browser") {
            var toolbar=new Panel { Dock=DockStyle.Top, Height=150 };
            toolbar.Controls.Add(app); form.Controls.Add(page);form.Controls.Add(toolbar);
        } else form.Controls.Add(app);
        form.Shown += async (_,_) => {
            try {
                var env=await CoreWebView2Environment.CreateAsync(null,profile);
                if (!Path.GetFullPath(env.UserDataFolder).Equals(profile,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Wrong isolated profile");
                await app.EnsureCoreWebView2Async(env);
                Restrict(app.CoreWebView2,env,fixture,true);
                if (args[1]=="browser") {
                    await page.EnsureCoreWebView2Async(env);
                    Restrict(page.CoreWebView2,env,fixture,false);
                    WireBrowser(app.CoreWebView2,page.CoreWebView2);
                }
                await Navigate(app.CoreWebView2,AppOrigin+"app.html");
                var evidence=args[1]=="browser"
                    ? await VerifyBrowser(app.CoreWebView2,page.CoreWebView2)
                    : await VerifyPlayer(app.CoreWebView2);
                Console.WriteLine(JsonSerializer.Serialize(new {
                    status="actual_application_behavior_verified",kind=args[1],evidence,
                    isolated_profile=true,local_fixture_only=true }));
                result=0;
            } catch(Exception e) { Console.Error.WriteLine(e.ToString()); }
            finally { form.Close(); }
        };
        Application.Run(form);
        return result;
    }
    static bool Allowed(string url,bool app) =>
        url.Equals("about:blank",StringComparison.OrdinalIgnoreCase) ||
        url.StartsWith(SiteOrigin,StringComparison.OrdinalIgnoreCase) ||
        (app && (url.StartsWith(AppOrigin,StringComparison.OrdinalIgnoreCase) || url.StartsWith("blob:"+AppOrigin,StringComparison.OrdinalIgnoreCase)));
    static void Restrict(CoreWebView2 view,CoreWebView2Environment env,string fixture,bool app) {
        if(app) view.SetVirtualHostNameToFolderMapping("fixture-app.invalid",fixture,
            CoreWebView2HostResourceAccessKind.DenyCors);
        view.SetVirtualHostNameToFolderMapping("fixture-sites.invalid",Path.Combine(fixture,"sites"),
            CoreWebView2HostResourceAccessKind.Allow);
        view.Settings.AreDevToolsEnabled=false;view.Settings.AreDefaultContextMenusEnabled=false;
        view.NavigationStarting += (_,e)=> { if(!Allowed(e.Uri,app))e.Cancel=true; };
        view.NewWindowRequested+=(_,e)=>e.Handled=true;
        view.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
        view.DownloadStarting+=(_,e)=>e.Cancel=true;
        view.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
        view.WebResourceRequested+=(_,e)=> {
            if(!Allowed(e.Request.Uri,app))e.Response=env.CreateWebResourceResponse(null,403,"Fixture scope only","");
        };
    }
    static Task Navigate(CoreWebView2 view,string uri) {
        var done=new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        EventHandler<CoreWebView2NavigationCompletedEventArgs>? handler=null;
        handler=(_,e)=> {
            view.NavigationCompleted-=handler;
            if (e.IsSuccess)done.TrySetResult(true);
            else done.TrySetException(new InvalidOperationException("Navigation failed: "+e.WebErrorStatus));
        };
        view.NavigationCompleted+=handler;
        view.Navigate(uri);
        return done.Task.WaitAsync(TimeSpan.FromSeconds(25));
    }
    static void WireBrowser(CoreWebView2 chrome,CoreWebView2 page) {
        void State(string status) => chrome.PostWebMessageAsJson(JsonSerializer.Serialize(new {
            type="state",url=page.Source,canBack=page.CanGoBack,canForward=page.CanGoForward,status}));
        page.NavigationCompleted+=(_,e)=>State(e.IsSuccess?"Loaded":"Navigation error");
        page.NavigationStarting+=(_,e)=>State("Loading");
        chrome.WebMessageReceived+=(_,e)=> {
            if(e.Source!=AppOrigin+"app.html")return;
            try {
                using var doc=JsonDocument.Parse(e.WebMessageAsJson);var msg=doc.RootElement;
                string? action=msg.GetProperty("action").GetString();
                if(action=="navigate"){
                    string? url=msg.GetProperty("url").GetString();
                    if(url is null || !url.StartsWith(SiteOrigin,StringComparison.OrdinalIgnoreCase)) {
                        State("Blocked: fixture address only");return;
                    }
                    page.Navigate(url);
                } else if(action=="back") { if(page.CanGoBack)page.GoBack(); }
                else if(action=="forward") { if(page.CanGoForward)page.GoForward(); }
                else if(action=="reload") { page.Reload(); }
                else State("Unknown action");
            } catch(Exception) { State("Invalid request"); }
        };
    }
    static async Task Wait(Func<Task<bool>> ready,string reason) {
        DateTime until=DateTime.UtcNow.AddSeconds(20);
        while(DateTime.UtcNow<until) {
            if(await ready())return;
            await Task.Delay(80);
        }
        throw new InvalidOperationException(reason);
    }
    static async Task<bool> Bool(CoreWebView2 v,string js) =>
        (await v.ExecuteScriptAsync(js))=="true";
    static async Task<string> Text(CoreWebView2 v,string js) =>
        JsonSerializer.Deserialize<string>(await v.ExecuteScriptAsync(js))??"";
    static async Task Assert(CoreWebView2 v,string js,string error) {
        if(!await Bool(v,js))throw new InvalidOperationException(error);
    }
    static string Quote(string value)=>JsonSerializer.Serialize(value);
    static async Task Go(CoreWebView2 chrome,CoreWebView2 page,string url,string expected) {
        await chrome.ExecuteScriptAsync("document.getElementById('address').value="+Quote(url)+
            ";document.getElementById('go').click();");
        await Wait(async()=>page.Source==url && await Text(page,"document.getElementById('js-proof').textContent")==expected,
            "Real page navigation or JavaScript did not complete");
        await Wait(()=>Bool(chrome,"document.getElementById('address').value==="+Quote(url)),"Address state mismatch");
    }
    static async Task<object> VerifyBrowser(CoreWebView2 chrome,CoreWebView2 page) {
        await Assert(chrome,"['address','go','back','forward','status'].every(x=>!!document.getElementById(x))","Missing browser control");
        await Go(chrome,page,SiteOrigin+"one.html","first actual JavaScript");
        await Assert(chrome,"['address','go','back','forward','status'].every(id=>{let e=document.getElementById(id),r=e.getBoundingClientRect();return r.width>0&&r.height>0&&r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=innerWidth&&getComputedStyle(e).visibility==='visible'&&getComputedStyle(e).display!=='none'})",
            "Browser controls or status are not visible in the actual native toolbar");
        await Go(chrome,page,SiteOrigin+"two.html","second actual JavaScript");
        if(!page.CanGoBack)throw new InvalidOperationException("No actual browser history");
        await chrome.ExecuteScriptAsync("document.getElementById('back').click()");
        await Wait(()=>Task.FromResult(page.Source==SiteOrigin+"one.html"),"Back did not navigate");
        await Wait(()=>Bool(chrome,"document.getElementById('address').value==="+Quote(SiteOrigin+"one.html")),"Back address did not follow");
        await chrome.ExecuteScriptAsync("document.getElementById('forward').click()");
        await Wait(()=>Task.FromResult(page.Source==SiteOrigin+"two.html"),"Forward did not navigate");
        await chrome.ExecuteScriptAsync("document.getElementById('address').value='not-an-address';document.getElementById('go').click()");
        await Wait(()=>Bool(chrome,"/error|invalid|blocked/i.test(document.getElementById('status').textContent)"),
            "Invalid address did not show error");
        if(page.Source!=SiteOrigin+"two.html")throw new InvalidOperationException("Invalid address changed actual page");
        return new {navigation=true,javascript=true,history_back=true,history_forward=true,address_state=true,error_state=true,toolbar_controls_visible=true};
    }
    static async Task LoadMedia(CoreWebView2 app,string url) {
        await app.ExecuteScriptAsync("loadMedia("+Quote(url)+")");
        await Wait(()=>Bool(app,"document.getElementById('media').currentSrc==="+Quote(url)+" && document.getElementById('media').readyState>=2 && document.getElementById('media').duration>2"),"Actual requested media does not decode");
    }
    static async Task ExercisePlayback(CoreWebView2 app) {
        await app.ExecuteScriptAsync("window.cobblePlaybackStart=document.getElementById('media').currentTime;document.getElementById('media').muted=true;document.getElementById('play').click()");
        await Wait(()=>Bool(app,"!document.getElementById('media').paused && document.getElementById('media').currentTime>window.cobblePlaybackStart+.2"),"Actual decoder position did not advance");
        await app.ExecuteScriptAsync("document.getElementById('pause').click()");
        await Wait(()=>Bool(app,"document.getElementById('media').paused"),"Pause did not stop actual playback");
        await app.ExecuteScriptAsync("document.getElementById('seek').value='2';document.getElementById('seek').dispatchEvent(new Event('input'));document.getElementById('seek').dispatchEvent(new Event('change'));");
        await Wait(()=>Bool(app,"Math.abs(document.getElementById('media').currentTime-2)<.2"),"Actual seek did not move media");
        await app.ExecuteScriptAsync("document.getElementById('volume').value='.35';document.getElementById('volume').dispatchEvent(new Event('input'));document.getElementById('volume').dispatchEvent(new Event('change'));");
        await Assert(app,"Math.abs(document.getElementById('media').volume-.35)<.02","Actual media volume unchanged");
    }
    static async Task<object> VerifyPlayer(CoreWebView2 app) {
        await Assert(app,"['file','media','play','pause','seek','volume','status'].every(x=>!!document.getElementById(x)) && typeof loadMedia==='function'","Missing player controls");
        await LoadMedia(app,SiteOrigin+"clip.mp4");
        await Assert(app,"document.getElementById('media').videoWidth>0","MP4 video track did not decode");
        await ExercisePlayback(app);
        await LoadMedia(app,SiteOrigin+"clip.webm");
        await Assert(app,"document.getElementById('media').videoWidth>0","WebM video track did not decode");
        await ExercisePlayback(app);
        // Exercise the actual user file-input event with differently encoded
        // owned audio files. Require a new blob source for each case; a stale
        // playable prior file cannot pass the next-format check.
        foreach((string name,string mime) in new[]{("song.mp3","audio/mpeg"),("song.flac","audio/flac"),("song.wav","audio/wav")}) {
            string prior=await Text(app,"document.getElementById('media').currentSrc");
            await app.ExecuteScriptAsync("(async()=>{let b=await(await fetch("+Quote(SiteOrigin+name)+")).blob();"
                +"let d=new DataTransfer();d.items.add(new File([b],"+Quote(name)+",{type:"+Quote(mime)+"}));"
                +"let f=document.getElementById('file');f.files=d.files;f.dispatchEvent(new Event('change'));})()");
            await Wait(()=>Bool(app,"document.getElementById('media').currentSrc.startsWith('blob:') && document.getElementById('media').currentSrc!=="+Quote(prior)+" && document.getElementById('media').readyState>=2"),"Actual file open did not decode "+name);
            await ExercisePlayback(app);
        }
        await app.ExecuteScriptAsync("loadMedia("+Quote(SiteOrigin+"missing.mp3")+")");
        await Wait(()=>Bool(app,"!!document.getElementById('media').error && /error|failed|unable/i.test(document.getElementById('status').textContent)"),"Actual media error not reported");
        return new {video_decoded=true,audio_decoded=true,local_file_open=true,play=true,pause=true,seek=true,volume=true,error_state=true,mp4_decoded=true,webm_decoded=true,mp3_decoded=true,flac_decoded=true,wav_decoded=true};
    }
}
