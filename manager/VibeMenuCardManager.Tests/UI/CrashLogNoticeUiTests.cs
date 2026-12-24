// Aether Card Manager, GPL-3.0-or-later.
// The start after a crash: the banner says where the crash log is, once (headless; every folder is a temp one).
using Avalonia.Controls;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

public class CrashLogNoticeUiTests
{
    static string Text(Control c) => string.Join("\n", Avalonia.LogicalTree.LogicalExtensions.GetSelfAndLogicalDescendants(c).OfType<TextBlock>().Select(b => b.Text));

    [Fact]
    public async Task The_start_after_a_crash_shows_where_the_log_is_and_the_start_after_that_does_not()
    {
        using var t = new TempCard();
        string logs = Path.Combine(t.Dir, "data"), app = Path.Combine(t.Dir, "programs", "app");
        string path = CrashLog.Write(logs, new InvalidOperationException("it broke"), CrashLog.Kind.Crash,
                                     new Core.Update.BuildInfo("0.3", null, null, true, 7), new DateTime(2026, 12, 24, 3, 4, 5, DateTimeKind.Utc), null)!;
        var (shown, said, again) = await HeadlessApp.Run(async () =>
        {
            UiSettings.PathOverrideForTests = Path.Combine(t.Dir, "now", "ui-settings.json");
            var w = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app, CrashDirForTests = logs };
            w.Show();
            w.ShowUpdateFailure();
            await w.OldFolderNoticeTask;
            bool shown = w.UpdateBanner.IsVisible;
            string said = shown ? Text(w.UpdateBanner.Child!) : "";
            w.Close();
            var next = new MainWindow(removableDriveListForTests: () => []) { AppDirForTests = app, CrashDirForTests = logs };
            next.Show();
            next.ShowUpdateFailure();
            await next.OldFolderNoticeTask;
            bool again = next.UpdateBanner.IsVisible;
            next.Close();
            return (shown, said, again);
        });
        Assert.True(shown);
        Assert.Contains(CrashLog.Notice(path), said);
        Assert.False(again);
    }
}
