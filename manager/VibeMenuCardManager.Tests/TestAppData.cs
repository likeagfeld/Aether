// Aether Card Manager, GPL-3.0-or-later.
// Before any test runs: the whole test process uses a temporary app-data folder (removed at exit), never the user's
// %AppData%\AetherCardManager (settings, backups, known hosts, online data). See TestAppDataTests.
using System.Runtime.CompilerServices;
using VibeMenuCardManager.Core.Backup;

namespace VibeMenuCardManager.Tests;

static class TestAppData
{
    [ModuleInitializer]
    internal static void UseATemporaryAppDataFolder()
    {
        string root = Path.Combine(Path.GetTempPath(), "aether-test-appdata-" + Environment.ProcessId + "-" + Guid.NewGuid().ToString("N")[..6]);
        AppDataDir.UseForTestRun(root);
        Core.Online.DiagnosticsDisc.Source = () => null;   // a test that wants the Diagnostics Tool passes its own disc
        Core.Music.MusicManifest.Source = () => null;      // and one that wants the menu music its own made-up file
        AppDomain.CurrentDomain.ProcessExit += (_, _) => { try { Directory.Delete(root, true); } catch (IOException) { } catch (UnauthorizedAccessException) { } };
    }
}
