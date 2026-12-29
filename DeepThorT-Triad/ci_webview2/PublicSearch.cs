using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Only an explicitly reviewed fixed-provider query. Read visible result
// cards, never follow links, log in, solve challenges, or execute page code
// supplied by a model. The offline hosted control cannot make network calls.
static class PublicSearch
{
    public const string FixtureQuery = "synthetic moon library";
    const string FixtureUri = "https://cobble-fixture.invalid/search";
    const string FixtureDocument = """
        <!doctype html><meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-result'; base-uri 'none'; form-action 'none'">
        <main><ol id="b_results"></ol></main>
        <script nonce="result">
        document.getElementById('b_results').innerHTML =
          '<li class="b_algo"><h2><a href="https://first.example.org/moon">Synthetic moon atlas</a></h2><p>Owned fixture atlas.</p></li>'+
          '<li class="b_algo"><h2><a href="https://second.example.org/library">Synthetic library catalogue</a></h2><p>Owned catalogue.</p></li>'+
          '<li class="b_algo" style="display:none"><h2><a href="https://hidden.example.org/hidden">Hidden result</a></h2></li>'+
          '<li class="b_algo"><h2><a href="https://www.bing.com/ck/a?redirect=secret">Tracking link</a></h2></li>';
        </script>
        """;
    const string Extract = """
        (() => {
          const visible = e => e && e.getClientRects().length > 0 &&
              getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility === 'visible';
          const challenge = document.querySelector('form[action*="captcha"], iframe[src*="captcha"], #b_captcha, #b_captcha_container');
          if (challenge || /verify (that )?you are human|unusual traffic|security challenge/i.test(document.title))
            return {status:'needs_user',results:[]};
          const rows = [], seen = new Set();
          for (const li of document.querySelectorAll('#b_results li.b_algo')) {
            const a = li.querySelector('h2 a[href]');
            if (!visible(li) || !visible(a)) continue;
            let url;
            try { url = new URL(a.href); } catch { continue; }
            if (url.protocol !== 'https:' || url.username || url.password ||
                url.hostname === 'bing.com' || url.hostname.endsWith('.bing.com') ||
                url.hostname.indexOf('.') < 0 || seen.has(url.href)) continue;
            const title = a.innerText.trim().slice(0,500);
            const p = li.querySelector('p');
            const snippet = visible(p) ? p.innerText.trim().slice(0,1000) : '';
            if (title.length === 0 || url.href.length > 2000) continue;
            seen.add(url.href); rows.push({title,url:url.href,snippet});
            if (rows.length === 10) break;
          }
          return {status:rows.length ? 'observed' : 'unavailable',results:rows};
        })()
        """;

    internal static int Run(bool fixture)
    {
        var temp = Path.GetFullPath(Directory.GetCurrentDirectory());
        if (!Path.GetFileName(temp).StartsWith("cobble-public-webview-", StringComparison.Ordinal) ||
            (File.GetAttributes(temp)&FileAttributes.ReparsePoint)!=0 ||
            (fixture && Environment.GetEnvironmentVariable("GITHUB_ACTIONS")!="true")) return 2;
        var request = Path.Combine(temp,"request.json");
        if (!File.Exists(request) || new FileInfo(request).Length>4096 ||
            (File.GetAttributes(request)&FileAttributes.ReparsePoint)!=0) return 2;
        using var doc=JsonDocument.Parse(File.ReadAllBytes(request));
        var root=doc.RootElement;
        if (root.ValueKind!=JsonValueKind.Object || root.EnumerateObject().Count()!=2 ||
            !root.TryGetProperty("query",out var q) || !root.TryGetProperty("count",out var c) ||
            q.ValueKind!=JsonValueKind.String || !c.TryGetInt32(out var count) || count<1 || count>10)
            return 2;
        var query=q.GetString()!;
        if (query.Length<1 || query.Length>300 || string.IsNullOrWhiteSpace(query) ||
            query.Any(ch=>char.IsControl(ch)) || (fixture && query!=FixtureQuery)) return 2;
        var uri=fixture?FixtureUri:"https://www.bing.com/search?q="+Uri.EscapeDataString(query);
        var profile=Path.Combine(temp,"cobble-search-"+Guid.NewGuid().ToString("N"));
        ApplicationConfiguration.Initialize();
        int exit=1;
        using var form=new OfflineWindow();
        using var view=new WebView2 {Dock=DockStyle.Fill};
        using var timer=new System.Windows.Forms.Timer {Interval=45000};
        form.Controls.Add(view);
        timer.Tick+=(_,_)=>{Console.Error.WriteLine("Public search timed out.");form.Close();};
        form.Shown+=async (_,_)=>{
            timer.Start();
            try {
                var env=await CoreWebView2Environment.CreateAsync(null,profile);
                if (!StringComparer.OrdinalIgnoreCase.Equals(Path.GetFullPath(env.UserDataFolder),profile))
                    throw new InvalidOperationException("Unexpected browser profile.");
                await view.EnsureCoreWebView2Async(env);
                var core=view.CoreWebView2;
                core.Settings.IsWebMessageEnabled=false;
                core.Settings.AreHostObjectsAllowed=false;
                core.Settings.AreDevToolsEnabled=false;
                core.Settings.AreDefaultScriptDialogsEnabled=false;
                core.Settings.AreDefaultContextMenusEnabled=false;
                core.NewWindowRequested+=(_,e)=>e.Handled=true;
                core.PermissionRequested+=(_,e)=>e.State=CoreWebView2PermissionState.Deny;
                core.DownloadStarting+=(_,e)=>e.Cancel=true;
                core.FrameNavigationStarting+=(_,e)=>e.Cancel=true;
                ulong? navigation=null;
                bool redirected=false;
                core.NavigationStarting+=(_,e)=>{
                    e.Cancel=e.Uri!=uri;
                    if(e.Cancel) redirected=true; else navigation=e.NavigationId;
                };
                core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
                core.WebResourceRequested+=(_,e)=>{
                    if(fixture) {
                        if(e.Request.Uri==FixtureUri && e.Request.Method=="GET")
                            e.Response=env.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes(FixtureDocument)),200,"OK","Content-Type: text/html; charset=utf-8");
                        else e.Response=env.CreateWebResourceResponse(null,403,"Offline fixture only","");
                    } else {
                        // Do not send the query or other browser traffic to
                        // third parties, subframes, or different providers.
                        if(!Uri.TryCreate(e.Request.Uri,UriKind.Absolute,out var u) ||
                           u.Scheme!="https" || u.Host!="www.bing.com" || !u.IsDefaultPort ||
                           e.Request.Method!="GET")
                            e.Response=env.CreateWebResourceResponse(null,403,"Reviewed provider only","");
                    }
                };
                core.NavigationCompleted+=async (_,e)=>{
                    if(navigation!=e.NavigationId)return;
                    try {
                        string status="unavailable";
                        var rows=new List<JsonElement>();
                        if(redirected)status="needs_user";
                        else if(e.IsSuccess && core.Source==uri) {
                            // Give JavaScript-rendered cards a bounded time to
                            // appear; only fixed extraction code is executed.
                            for(int attempt=0;attempt<5;attempt++){
                                using var data=JsonDocument.Parse(await core.ExecuteScriptAsync(Extract));
                                status=data.RootElement.GetProperty("status").GetString()!;
                                rows=data.RootElement.GetProperty("results").EnumerateArray().Take(count).Select(x=>x.Clone()).ToList();
                                if(status!="unavailable")break;
                                await Task.Delay(250);
                            }
                        }
                        Console.WriteLine(JsonSerializer.Serialize(new {
                            status, results=rows, query, count, provider="bing",
                            runtime_version=env.BrowserVersionString, separate_profile=true,
                            owned_offline_fixture=fixture, network_search_attempted=!fixture,
                            personal_tabs_used=false, sources_opened=false, claims_verified=false
                        }));
                        exit=0;
                    } catch(Exception ex){Console.Error.WriteLine(ex.GetType().Name+": "+ex.Message);}
                    finally{timer.Stop();form.Close();}
                };
                core.Navigate(uri);
            } catch(Exception ex){Console.Error.WriteLine(ex.GetType().Name+": "+ex.Message);timer.Stop();form.Close();}
        };
        Application.Run(form);
        return exit;
    }
}
