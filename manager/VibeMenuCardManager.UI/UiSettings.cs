// Aether Card Manager, GPL-3.0-or-later.
// The window's own layout preferences ("remember the user's splitter positions across launches").
// Never card data -- this never touches an SD card, and holds nothing from one.
using System.Text.Json;

namespace VibeMenuCardManager.UI;

public sealed class UiSettings
{
    public double? TreePaneWidth { get; set; }
    public double? DetailsPaneWidth { get; set; }
    /// <summary>Look for a newer Card Manager on GitHub at start (Help > Check for updates on start).</summary>
    public bool CheckForUpdates { get; set; } = true;
    /// <summary>View > Theme: "Dark" (the default, also for a missing or unknown value) or "Light".</summary>
    public string? Theme { get; set; }
    /// <summary>Convert disc images: where the user's own chdman (MAME) is, when it is not on the PATH.</summary>
    public string? ChdmanPath { get; set; }
    /// <summary>Set up Aether Online: the DreamPi last connected to (never its password).</summary>
    public string? OnlineSetupHost { get; set; }
    public int? OnlineSetupPort { get; set; }
    public string? OnlineSetupUser { get; set; }
    /// <summary>This computer's install: the folder aether-sbhelper goes in, the Python, the NetLink tunnel folder.</summary>
    public string? OnlineSetupRoot { get; set; }
    public string? OnlineSetupPython { get; set; }
    public string? OnlineSetupNetlinkDir { get; set; }
    /// <summary>The modem's COM port for Aether's own NetLink tunnel (Windows), remembered.</summary>
    public string? OnlineTunnelCom { get; set; }
    /// <summary>Start the online helper (and on Windows the tunnel) when the Card Manager opens; off by default.</summary>
    public bool OnlineAutoStart { get; set; }
    /// <summary>The sidebar badge: null (not set up), "ready" or "attention", as the setup window last found it.</summary>
    public string? OnlineSetupState { get; set; }
    /// <summary>The one-time "Play online?" card was dismissed (or the setup opened from it).</summary>
    public bool OnlineWelcomeDismissed { get; set; }
    /// <summary>The retail image each online game was last made from (the feed's disc name -> path): Update in one click.</summary>
    public Dictionary<string, string> OnlineImages { get; set; } = new();
    /// <summary>The offer to import an older version's settings was answered (it is made once).</summary>
    public bool OlderImportOffered { get; set; }

    /// <summary>Tests: a path under the scratch/temp area, never the real per-user settings file. Per
    /// async flow (each test its own): parallel test classes setting and clearing it around awaits never see each
    /// other's file.</summary>
    public static string? PathOverrideForTests { get => Override.Value; set => Override.Value = value; }
    static readonly AsyncLocal<string?> Override = new();

    static string DefaultPath() =>
        Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "ui-settings.json");

    static string Path_() => VibeMenuCardManager.Core.Backup.AppDataDir.Guard(PathOverrideForTests ?? DefaultPath());

    /// <summary>The settings file this flow reads and writes.</summary>
    public static string ResolvedPath => Path_();

    public static UiSettings Load()
    {
        try
        {
            string p = Path_();
            if (!File.Exists(p)) return new UiSettings();
            return JsonSerializer.Deserialize<UiSettings>(File.ReadAllText(p)) ?? new UiSettings();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException)
        {
            return new UiSettings();
        }
    }

    public void Save()
    {
        try
        {
            string p = Path_();
            string? dir = System.IO.Path.GetDirectoryName(p);
            if (dir != null && dir != "") Directory.CreateDirectory(dir);
            File.WriteAllText(p, JsonSerializer.Serialize(this));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }
}
