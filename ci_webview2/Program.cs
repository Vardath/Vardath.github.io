using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed class OfflineWindow : Form
{
    protected override bool ShowWithoutActivation => true;

    internal OfflineWindow()
    {
        Opacity = 0;
        ShowInTaskbar = false;
        Width = 480;
        Height = 260;
    }
}

static class Program
{
    const string Baseline = "Preview length: 42 seconds";
    const string FixtureUri = "https://cobble-fixture.invalid/index.html";
    const string FixtureDocument = """
        <!doctype html><meta charset="utf-8">
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-embeddedsmoke'; base-uri 'none'; form-action 'none'">
        <h1>Still loading</h1><script nonce="embeddedsmoke">
        document.querySelector('h1').textContent = 'Preview length: ' + (6 * 7) + ' seconds';
        </script>
        """;


    [STAThread]
    static int Main(string[] args)
    {
        if (!OperatingSystem.IsWindows()) return 2;
        if (args.Length==1 && args[0]=="--public-search") return PublicSearch.Run(false);
        if (args.Length==1 && args[0]=="--owned-search-fixture") return PublicSearch.Run(true);
        bool owned = args.Length == 1 && args[0] == "--owned-offline";
        if (!owned && (args.Length != 0 ||
            Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true")) return 2;
        var temp = Path.GetFullPath(Directory.GetCurrentDirectory());
        var prefix = owned ? "cobble-offline-webview-" : "cobble-webview-output-";
        if (!Path.GetFileName(temp).StartsWith(prefix, StringComparison.Ordinal) ||
            (File.GetAttributes(temp) & FileAttributes.ReparsePoint) != 0)
            return 2;
        var profile = Path.Combine(temp, "cobble-webview-" + Guid.NewGuid().ToString("N"));
        ApplicationConfiguration.Initialize();
        int exit = 1;
        using (var form = new OfflineWindow())
        using (var view = new WebView2 { Dock = DockStyle.Fill })
        using (var timer = new System.Windows.Forms.Timer { Interval = 45000 })
        {
            form.Controls.Add(view);
            timer.Tick += (_, _) => { Console.Error.WriteLine("Embedded fixture timed out."); form.Close(); };
            form.Shown += async (_, _) =>
            {
                timer.Start();
                try
                {
                    var env = await CoreWebView2Environment.CreateAsync(null, profile);
                    if (!StringComparer.OrdinalIgnoreCase.Equals(Path.GetFullPath(env.UserDataFolder), profile))
                        throw new InvalidOperationException("Unexpected WebView2 profile.");
                    await view.EnsureCoreWebView2Async(env);
                    var core = view.CoreWebView2;
                    core.Settings.IsWebMessageEnabled = false;
                    core.Settings.AreHostObjectsAllowed = false;
                    core.Settings.AreDevToolsEnabled = false;
                    core.Settings.AreDefaultScriptDialogsEnabled = false;
                    core.Settings.AreDefaultContextMenusEnabled = false;
                    core.NewWindowRequested += (_, e) => e.Handled = true;
                    core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
                    core.DownloadStarting += (_, e) => e.Cancel = true;
                    ulong? fixtureNavigation = null;
                    core.NavigationStarting += (_, e) =>
                    {
                        e.Cancel = e.Uri != FixtureUri;
                        if (!e.Cancel) fixtureNavigation = e.NavigationId;
                    };
                    core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
                    core.WebResourceRequested += (_, e) =>
                    {
                        if (e.Request.Uri == FixtureUri && e.Request.Method == "GET")
                            e.Response = env.CreateWebResourceResponse(
                                new MemoryStream(Encoding.UTF8.GetBytes(FixtureDocument)),
                                200, "OK", "Content-Type: text/html; charset=utf-8");
                        else
                            e.Response = env.CreateWebResourceResponse(null, 403, "Offline fixture only", "");
                    };
                    core.NavigationCompleted += async (_, e) =>
                    {
                        if (fixtureNavigation != e.NavigationId) return;
                        try
                        {
                            if (!e.IsSuccess)
                                throw new InvalidOperationException("Owned embedded fixture did not load: " + e.WebErrorStatus);
                            if (core.Source != FixtureUri)
                                throw new InvalidOperationException("Unexpected embedded fixture origin.");
                            string encoded = await core.ExecuteScriptAsync("document.querySelector('h1').textContent");
                            if (JsonSerializer.Deserialize<string>(encoded) != Baseline)
                                throw new InvalidOperationException("Embedded runtime did not compute the expected heading.");
                            Console.WriteLine(JsonSerializer.Serialize(new {
                                source_commit = owned ? null : Environment.GetEnvironmentVariable("GITHUB_SHA"),
                                runtime_version = env.BrowserVersionString, observed_text = Baseline,
                                embedded_webview2 = true, owned_offline_fixture = true, separate_profile = true,
                                personal_tabs_used = false, from_cobble_chat = false, full_browser_feature_verified = false
                            }));
                            exit = 0;
                        }
                        catch (Exception ex) { Console.Error.WriteLine(ex.GetType().Name + ": " + ex.Message); }
                        finally { timer.Stop(); form.Close(); }
                    };
                    core.Navigate(FixtureUri);
                }
                catch (Exception ex)
                {
                    Console.Error.WriteLine(ex.GetType().Name + ": " + ex.Message);
                    timer.Stop();
                    form.Close();
                }
            };
            Application.Run(form);
        }
        // The parent owns the scratch directory and waits for every process
        // in its browser job to close before deleting the profile.
        return exit;
    }
}
