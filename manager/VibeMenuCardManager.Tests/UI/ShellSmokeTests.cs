// VibeMenu Card Manager, GPL-3.0-or-later.
// The Avalonia shell on Avalonia's headless platform (no display): the main window imports saves through Core only
// after CardWriteGuard's confirmation, refuses a system drive without asking, writes nothing when the user declines,
// shows progress and cancels between files; the About dialog shows every credit row of CREDITS.md.
using Avalonia;
using Avalonia.Headless;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public static class HeadlessApp
{
    /// <summary>Tests of this fixture: run on the session's thread inside the set-up of the test that set it (it
    /// travels with that test's own flow, so no other test's set-up meets it), after the session has reset the
    /// dispatcher and just before the headless platform starts.</summary>
    public static readonly AsyncLocal<Action?> BeforePlatformForTests = new();

    /// <summary>How many set-ups were done again (see Run).</summary>
    public static int SetUpsDoneAgain => Volatile.Read(ref s_again);
    static int s_again;
    static volatile string? s_owner;

    /// <summary>One line per set-up done again; also appended to the file AETHER_HEADLESS_LOG names, so a run can
    /// say how often it happened and which thread had taken the dispatcher.</summary>
    public static readonly System.Collections.Concurrent.ConcurrentQueue<string> Redone = new();
    /// <summary>3; AETHER_HEADLESS_TRIES=0 switches the doing-again off (to see HeadlessSetUpTests fail without it).</summary>
    static readonly int Tries = int.TryParse(Environment.GetEnvironmentVariable("AETHER_HEADLESS_TRIES"), out int n) ? n : 3;

    public static AppBuilder BuildAvaloniaApp()
    {
        var b = AppBuilder.Configure<App>().UseHeadless(new AvaloniaHeadlessPlatformOptions());
        var start = b.WindowingSubsystemInitializer!;
        return b.UseWindowingSubsystem(() =>
        {
            BeforePlatformForTests.Value?.Invoke();
            try { start(); }
            catch (InvalidOperationException)
            {
                // who has the dispatcher this thread was refused: said with each set-up done again (Redone)
                var th = Avalonia.Threading.Dispatcher.UIThread.Thread;
                s_owner = $"thread {th.ManagedThreadId}{(!th.IsAlive ? " (ended)" : th.IsThreadPoolThread ? " (pool)" : " (not pool)")} '{th.Name}', the session's is {Environment.CurrentManagedThreadId}";
                throw;
            }
        }, b.WindowingSubsystemName ?? "Headless");
    }

    public static readonly Lazy<HeadlessUnitTestSession> Session = new(() => HeadlessUnitTestSession.StartNew(typeof(HeadlessApp)));

    /// <summary>Runs a test on the session's thread with a fresh application. A set-up that fails before the test's
    /// own code has started, because another thread took Avalonia's static UI dispatcher in the moment the session
    /// had reset it (HeadlessSetUpTests), is done again: the next set-up resets the dispatcher once more. An error
    /// of the test's own, or any error once its code has started, is never tried again.</summary>
    public static async Task<T> Run<T>(Func<Task<T>> f)
    {
        for (int attempt = 0; ; attempt++)
        {
            bool started = false;
            try { return await Session.Value.Dispatch(() => { started = true; return f(); }, CancellationToken.None); }
            catch (InvalidOperationException e) when (!started && attempt < Tries && e.StackTrace?.Contains("EnsureIsolatedApplication") == true) 
            {
                Interlocked.Increment(ref s_again);
                string line = $"set-up done again (attempt {attempt + 1}): the dispatcher was taken by {s_owner ?? "?"}";
                Redone.Enqueue(line);
                if (Environment.GetEnvironmentVariable("AETHER_HEADLESS_LOG") is { Length: > 0 } log)
                    try { File.AppendAllText(log, line + Environment.NewLine); } catch (IOException) { }
            }
        }
    }
}

// Seen three times on the Windows runner in about fifteen runs (2026-12-23/24), each time another window test, before
// the test's own code ran: "The calling thread cannot access this object because a different thread owns it", thrown
// by the headless platform's own start (Compositor -> DefaultRenderLoop.Add -> Dispatcher.VerifyAccess). Every test
// gets a fresh application on the one session thread, and the session resets Avalonia's static UI dispatcher first
// (HeadlessUnitTestSession.EnsureIsolatedApplication: Dispatcher.ResetBeforeUnitTests, then AppBuilder.SetupUnsafe);
// after a reset, Dispatcher.UIThread is made anew for whichever thread reads it first (Avalonia 12.1.6,
// Dispatcher.ThreadStorage.cs: "s_uiThread ?? CurrentDispatcher"). When that is another thread (a background post of
// the program left over from the test before, or a test class running beside this one), the set-up's own thread is
// refused. Here that read is made on purpose at exactly that moment. Tests only: the program never resets it.
public class HeadlessSetUpTests
{
    [Fact]
    public async Task A_set_up_that_finds_the_dispatcher_taken_by_another_thread_is_done_again_and_the_test_runs()
    {
        int touched = 0, ran = 0, before = HeadlessApp.SetUpsDoneAgain, session = 0, other = 0;
        HeadlessApp.BeforePlatformForTests.Value = () =>
        {
            if (Interlocked.Exchange(ref touched, 1) != 0) return;
            session = Environment.CurrentManagedThreadId;
            // a thread of its own: the session's thread is a pool thread, and a Task waited for there is mostly run
            // on that very thread (then nothing is taken: 77961d5 and 83389f2 on the runner)
            var th = new Thread(() => { other = Environment.CurrentManagedThreadId; _ = Avalonia.Threading.Dispatcher.UIThread.CheckAccess(); });
            th.Start();
            th.Join();
        };
        await HeadlessApp.Run(async () => { await Task.Yield(); ran++; return 0; });
        Assert.Equal(1, touched);
        Assert.True(other != 0 && other != session, $"the touch was not made by another thread ({other}, the session's {session})");
        Assert.Equal(1, ran);
        Assert.True(HeadlessApp.SetUpsDoneAgain > before, "the other thread took the dispatcher and no set-up was done again: nothing was tested");
    }
}

public class ShellSmokeTests
{
    /// <summary>A window for a temp card: the system volumes as given (none by default), and the fixed-disk override
    /// ticked for the temp card's volume (a temp folder is on a fixed disk), as a user would after the first refusal.</summary>
    static MainWindow Window(string dir, bool answer, List<string>? asked = null, IReadOnlyList<string>? systemVolumes = null,
                             bool overrideFixed = true)
    {
        var w = new MainWindow(removableDriveListForTests: () => [])
        {
            SystemVolumes = systemVolumes ?? [],
            Ask = (_, title, text) => { asked?.Add(text); return Task.FromResult(answer); },
        };
        w.CardPath.Text = dir;
        if (overrideFixed) w.AllowFixedVolumeForTests(VibeMenuCardManager.Core.Card.VolumeResolver.Resolve(dir).Id!);
        return w;
    }

    // "Import from Kai/Rings…" (RunImport) is removed for 0.1 (returns post-0.1 with proper UI) -- its own
    // CardWriteGuard/cancel/golden-import tests went with it; Core.Saves.SaveImporter's own tests are untouched.

    [Fact]
    public async Task Build_card_builds_and_installs_after_the_confirmation_and_a_decline_writes_nothing()
    {
        using var card = new TempCard();
        card.Realize(System.Text.Json.JsonDocument.Parse(File.ReadAllText(Card.BuildCheck.Case("card.json"))).RootElement);
        string root = Path.Combine(card.Dir, "card");
        string release = Card.ReleaseFixture.Make(Path.Combine(card.Dir, "release"));
        var before = card.Manifest();
        var asked = new List<string>();
        var (declined, unchanged, built) = await HeadlessApp.Run(async () =>
        {
            var no = Window(root, false);
            no.ReleasePath.Text = release;
            await no.RunBuild();
            bool same = before.SequenceEqual(card.Manifest());
            var w = Window(root, true, asked);
            w.ReleasePath.Text = release;
            w.CoversZip.Text = Card.BuildCheck.Case("covers.zip");
            w.ArtCache.Text = Card.BuildCheck.Case("art_cache");
            await w.RunBuild();
            Assert.True(w.BuildCard.IsEnabled);
            return (no.Status.Text ?? "", same, w.Status.Text ?? "");
        });
        Assert.EndsWith("cancelled, nothing was written", declined);
        Assert.True(unchanged);
        Assert.True(built.StartsWith("Built and installed: 17 images, 16 matched", StringComparison.Ordinal), built);
        var text = Assert.Single(asked);
        Assert.Contains("/menu.bin is never touched", text);
        Assert.True(File.Exists(Path.Combine(root, "autoboot.iso")) && File.Exists(Path.Combine(root, "aether", "ART.PAK")));
    }

    [Fact]
    public async Task Build_card_without_the_font_says_the_JP_titles_were_not_rendered()
    {
        using var card = new TempCard();
        card.Realize(System.Text.Json.JsonDocument.Parse(File.ReadAllText(Card.BuildCheck.Case("card.json"))).RootElement);
        string root = Path.Combine(card.Dir, "card");
        string release = Card.ReleaseFixture.Make(Path.Combine(card.Dir, "release"));
        string status = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, true);
            w.ReleasePath.Text = release;
            w.FontPath = Path.Combine(card.Dir, "none.otf");
            await w.RunBuild();
            return w.Status.Text ?? "";
        });
        Assert.StartsWith("Built and installed:", status);
        Assert.Contains("WARNING: JP titles were NOT rendered: font missing at", status);
    }

    [Fact]
    public async Task Build_card_refuses_a_system_drive_and_an_incomplete_release_without_asking()
    {
        using var card = new TempCard();
        card.Realize(System.Text.Json.JsonDocument.Parse(File.ReadAllText(Card.BuildCheck.Case("card.json"))).RootElement);
        string root = Path.Combine(card.Dir, "card");
        string release = Card.ReleaseFixture.Make(Path.Combine(card.Dir, "release"));
        File.Delete(Path.Combine(release, "LAUNCHER.BIN"));
        var before = card.Manifest();
        var asked = new List<string>();
        var (sys, partial) = await HeadlessApp.Run(async () =>
        {
            var a = Window(root, true, asked, [VibeMenuCardManager.Core.Card.VolumeResolver.Resolve(root).Id!]);
            a.ReleasePath.Text = release;
            await a.RunBuild();
            var b = Window(root, true, asked);
            b.ReleasePath.Text = release;
            await b.RunBuild();
            return (a.Status.Text ?? "", b.Status.Text ?? "");
        });
        Assert.Contains("is on the system drive", sys);
        Assert.Contains("LAUNCHER.BIN", partial);
        Assert.Empty(asked);
        Assert.Equal(before, card.Manifest());
    }

    // "Tidy saves" (RunTidy) is removed for 0.1 (returns post-0.1 with proper UI) -- its own CardWriteGuard/cancel/
    // golden-tidy tests went with it; Core.Saves.SaveTidy's own tests are untouched.

    /// <summary>Final review I-5: a close during Build card never leaves half a card: it cancels the build while that is
    /// still safe (nothing replaced yet), else waits for the install transaction to finish; then the window closes.</summary>
    [Fact]
    public async Task Closing_during_a_card_write_waits_for_it_to_stop_safely()
    {
        using var card = new TempCard();
        card.Realize(System.Text.Json.JsonDocument.Parse(File.ReadAllText(Card.BuildCheck.Case("card.json"))).RootElement);
        string root = Path.Combine(card.Dir, "card");
        string release = Card.ReleaseFixture.Make(Path.Combine(card.Dir, "release"));
        var (built, closed, busyAtClose) = await HeadlessApp.Run(async () =>
        {
            var w = Window(root, true);
            w.ReleasePath.Text = release;
            bool isClosed = false, busy = false;
            string atClose = "";
            w.Closed += (_, _) => { isClosed = true; atClose = w.Status.Text ?? ""; };
            w.Show();
            w.WorkStarted = () => Avalonia.Threading.Dispatcher.UIThread.Post(() => { busy = w.IsBusy; w.Close(); });
            await w.RunBuild();
            await Task.Delay(50);
            Avalonia.Threading.Dispatcher.UIThread.RunJobs();
            return (atClose, isClosed, busy);
        });
        Assert.True(busyAtClose);                                  // the close came while the build ran
        Assert.True(closed);                                       // the window went only once the build had stopped
        if (built.StartsWith("Built and installed", StringComparison.Ordinal))
        {   // past the point where stopping is safe: it finished
            Assert.Equal(File.ReadAllBytes(Path.Combine(card.Dir, "release", "autoboot.iso")), File.ReadAllBytes(Path.Combine(root, "autoboot.iso")));
            Assert.True(File.Exists(Path.Combine(root, "aether", "ART.PAK")));
        }
        else
        {   // the close cancelled it while that was still safe (the 0.2 Cancel): nothing on the card was replaced
            Assert.Contains("cancelled", built);
            Assert.False(File.Exists(Path.Combine(root, "autoboot.iso")));
            Assert.Empty(Directory.EnumerateFiles(root, "*.omsat-new", SearchOption.AllDirectories));
        }
    }

    [Fact]
    public async Task The_about_dialog_shows_every_credit_row()
    {
        int want = Credits.All().Sum(s => s.Rows.Count);
        int shown = await HeadlessApp.Run(() =>
        {
            var a = new AboutWindow();
            a.Show();
            a.Close();
            return Task.FromResult(a.RowsShown);
        });
        Assert.Equal(want, shown);
    }

    [Fact]
    public async Task The_about_dialog_shows_the_authorship_line_and_a_clickable_repo_link()
    {
        string? clicked = null;
        var prevOpen = AboutWindow.OpenUrl;
        AboutWindow.OpenUrl = url => clicked = url;
        try
        {
            var (createdBy, linkText, tag) = await HeadlessApp.Run(() =>
            {
                var a = new AboutWindow();
                a.Show();
                a.ClickRepoLink();
                a.Close();
                return Task.FromResult((a.CreatedByLine.Text, a.RepoLink.Text, a.TagLine.Text));
            });
            Assert.Equal(AboutWindow.CreatedByText, createdBy);
            Assert.Equal("by FARKUS & RUDGER", tag);                        // the menu's startup tag, its first line
            Assert.Equal(AboutWindow.RepoUrl, linkText);
            Assert.Equal(AboutWindow.RepoUrl, clicked);
        }
        finally { AboutWindow.OpenUrl = prevOpen; }
    }

    [Fact]
    public async Task The_about_dialog_names_the_numbered_beta()
    {
        string? line = await HeadlessApp.Run(() =>
        {
            var a = new AboutWindow();
            a.Show();
            a.Close();
            return Task.FromResult(a.VersionLine.Text);
        });
        var me = VibeMenuCardManager.Core.Update.BuildInfo.Running();
        Assert.Equal($"{Credits.Product} {me.DisplayVersion}", line);
        Assert.Equal(me.Beta > 0 ? $"{Credits.Version} beta {me.Beta}" : Credits.Version, me.DisplayVersion);
    }
}
