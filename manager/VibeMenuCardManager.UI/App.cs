// Aether Card Manager, GPL-3.0-or-later. Derived from GD MENU Card Manager (sonik-br, Derek Pascarella / ateam).
// The program's start: the theme, the update left unfinished, and the main window. The UI is built in code, without XAML.
using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Themes.Fluent;

namespace VibeMenuCardManager.UI;

public sealed class App : Application
{
    public override void Initialize()
    {
        // macOS names the application menu after this
        Name = VibeMenuCardManager.Core.About.Credits.Product;
        // Fluent's own accent is Aether's blue, not the system's
        Styles.Add(new FluentTheme
        {
            Palettes =
            {
                [Avalonia.Styling.ThemeVariant.Light] = new ColorPaletteResources { Accent = Avalonia.Media.Color.FromRgb(0x0a, 0x5c, 0xb5) },
                [Avalonia.Styling.ThemeVariant.Dark] = new ColorPaletteResources { Accent = Avalonia.Media.Color.FromRgb(0x3f, 0xa9, 0xff) },
            },
        });
        // Dark until the saved choice is read, which only the real app does: a test must not read the player's settings.
        AppTheme.Use(ThemeKind.Dark);
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime d)
        {
            // For developers: "--card <path>" opens that folder as the only drive, so that no real card is opened. The path
            // must not contain a space: the drive list cuts its entries at the first one.
            string? card = null;
            var args = d.Args ?? [];
            string? theme = null;
            for (int i = 0; i + 1 < args.Length; i++)
            {
                if (args[i] == "--card") card = args[i + 1];
                if (args[i] == "--theme") theme = args[i + 1];   // for screenshots: light or dark, never saved
            }
            AppTheme.Use(AppTheme.Parse(theme ?? UiSettings.Load().Theme));
            // The automatic backup is a parameter because the constructor can already open a card. Off for --card: a
            // scratch folder must not fill the player's backups.
            d.MainWindow = card != null
                ? new MainWindow(removableDriveListForTests: () => [card], autoBackupOnOpen: false)
                : new MainWindow(autoBackupOnOpen: true, checkUpdatesOnStart: true);
        }
        base.OnFrameworkInitializationCompleted();
    }
}

public static class Program
{
    [STAThread]
    public static int Main(string[] args)
    {
        // files of two versions side by side may not even have this method: then the app starts as well as it can
        try { if (RecoversUpdate()) return 0; }
        catch (Exception) { }
        try { LogsCrashes(); }
        catch (Exception) { }
        try { return BuildAvaloniaApp().StartWithClassicDesktopLifetime(args); }
        catch (Exception e) when (Logged(e)) { throw; }
    }

    /// <summary>Lets a cut-off update's own updater finish or undo it before anything else is loaded; the updater starts
    /// the app again. If this fails, the app starts as usual.</summary>
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static bool RecoversUpdate()
    {
        try { return Core.Update.AppUpdate.Recover(AppContext.BaseDirectory, Environment.ProcessId, s => System.Diagnostics.Process.Start(s)?.Dispose()); }
        catch (Exception) { return false; }
    }

    /// <summary>From here on an exception nothing catches leaves a crash log in the app-data folder; the next start says
    /// where it is.</summary>
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static void LogsCrashes() => Core.About.CrashLog.Install(Core.Backup.AppDataDir.Get());

    /// <summary>Writes the crash log of an exception from the window's main loop. Always false, so the exception goes on as
    /// if nothing had looked at it.</summary>
    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    static bool Logged(Exception e)
    {
        try { Core.About.CrashLog.WriteNow(Core.Backup.AppDataDir.Get(), e, Core.About.CrashLog.Kind.Crash); }
        catch (Exception) { }
        return false;
    }

    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<App>().UsePlatformDetect().LogToTrace();
}
