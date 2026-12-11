// Aether Card Manager, GPL-3.0-or-later.
// No test may ever read or write the real per-user app-data folder (%AppData%\AetherCardManager: UI settings,
// backups, known hosts, online data). The test assembly points the whole process at a temporary folder when it loads
// (TestAppData), and the app's folder refuses to resolve to the real one in a test run. A test's own settings file
// (UiSettings.PathOverrideForTests) belongs to that test's async flow only, so parallel test classes setting and
// clearing it around awaits never see each other's file.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests;

public class TestAppDataTests
{
    static string Real => Path.GetFullPath(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), AppDataDir.Name));

    static bool Under(string path, string dir) =>
        Path.GetFullPath(path).StartsWith(Path.TrimEndingDirectorySeparator(dir) + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)
        || string.Equals(Path.GetFullPath(path), dir, StringComparison.OrdinalIgnoreCase);

    [Fact]
    public void The_app_data_folder_in_a_test_run_is_never_the_real_one()
    {
        Assert.False(Under(AppDataDir.Get(), Real), AppDataDir.Get());
        Assert.False(Under(UiSettings.ResolvedPath, Real), UiSettings.ResolvedPath);
        Assert.False(Under(CardBackup.DefaultRoot(), Real), CardBackup.DefaultRoot());
        Assert.StartsWith(Path.GetFullPath(Path.GetTempPath()), Path.GetFullPath(AppDataDir.Get()), StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Resolving_the_real_folder_in_a_test_run_throws()
    {
        Assert.Throws<InvalidOperationException>(() => AppDataDir.Guard(Real));
        AppDataDir.Guard(AppDataDir.Get());                                           // the test folder is fine
    }

    [Fact]
    public async Task A_tests_own_settings_file_stays_in_its_own_async_flow()
    {
        var mine = Path.Combine(Path.GetTempPath(), "mine.json");
        var go = new TaskCompletionSource();
        string? seenElsewhere = "unset";
        var other = Task.Run(async () => { await go.Task; seenElsewhere = UiSettings.PathOverrideForTests; });
        UiSettings.PathOverrideForTests = mine;
        try
        {
            go.SetResult();
            await other;
            Assert.Null(seenElsewhere);                                                // another test's flow never sees it
            Assert.Equal(mine, UiSettings.ResolvedPath);
        }
        finally { UiSettings.PathOverrideForTests = null; }
    }

    [Fact]
    public async Task A_tests_own_settings_file_reaches_the_headless_UI_thread()
    {
        var mine = Path.Combine(Path.GetTempPath(), "mine-ui.json");
        UiSettings.PathOverrideForTests = mine;
        try { Assert.Equal(mine, await UI.HeadlessApp.Run(() => Task.FromResult(UiSettings.ResolvedPath))); }
        finally { UiSettings.PathOverrideForTests = null; }
    }

    /// <summary>The other per-test overrides are per async flow too: a backup or "leave it here" file of one test
    /// never lands in another's folder.</summary>
    [Fact]
    public async Task The_backup_root_and_leave_file_overrides_stay_in_their_own_async_flow()
    {
        var go = new TaskCompletionSource();
        (string? Root, string? Leave) seen = ("unset", "unset");
        var other = Task.Run(async () => { await go.Task; seen = (CardBackup.RootOverrideForTests, MainWindow.LeavePathOverrideForTests); });
        CardBackup.RootOverrideForTests = Path.Combine(Path.GetTempPath(), "mine-backups");
        MainWindow.LeavePathOverrideForTests = Path.Combine(Path.GetTempPath(), "mine-leave.json");
        try
        {
            go.SetResult();
            await other;
            Assert.Equal((null, null), seen);
            Assert.Equal(Path.Combine(Path.GetTempPath(), "mine-backups"), CardBackup.Root());
        }
        finally { CardBackup.RootOverrideForTests = null; MainWindow.LeavePathOverrideForTests = null; }
    }
}
