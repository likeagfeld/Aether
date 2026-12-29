// Aether Card Manager, GPL-3.0-or-later.
// The app's own settings on this PC. Nothing here comes from a card or goes to one.
using System.Text.Json;

namespace VibeMenuCardManager.UI;

public sealed class UiSettings
{
    public double? TreePaneWidth { get; set; }
    public double? DetailsPaneWidth { get; set; }
    /// <summary>Look for a newer Card Manager at the start.</summary>
    public bool CheckForUpdates { get; set; } = true;
    /// <summary>"Dark" or "Light"; a missing or unknown value means Dark.</summary>
    public string? Theme { get; set; }
    /// <summary>The player's own chdman, when it is not on the PATH.</summary>
    public string? ChdmanPath { get; set; }
    /// <summary>The DreamPi connected to last; its password is never kept.</summary>
    public string? OnlineSetupHost { get; set; }
    public int? OnlineSetupPort { get; set; }
    public string? OnlineSetupUser { get; set; }
    /// <summary>The folder the helper was installed in on this computer.</summary>
    public string? OnlineSetupRoot { get; set; }
    public string? OnlineSetupPython { get; set; }
    public string? OnlineSetupNetlinkDir { get; set; }
    /// <summary>The modem's COM port for the tunnel (Windows).</summary>
    public string? OnlineTunnelCom { get; set; }
    /// <summary>Start the online helper when the Card Manager opens.</summary>
    public bool OnlineAutoStart { get; set; }
    /// <summary>What the setup window found last: "ready", "attention", or null (not set up).</summary>
    public string? OnlineSetupState { get; set; }
    /// <summary>The "Play online?" card was closed, or used once.</summary>
    public bool OnlineWelcomeDismissed { get; set; }
    /// <summary>The retail image each online game was last made from, by the list's disc name.</summary>
    public Dictionary<string, string> OnlineImages { get; set; } = new();
    /// <summary>The one offer to import an older version's settings was answered.</summary>
    public bool OlderImportOffered { get; set; }

    /// <summary>Tests: a scratch file in place of the per-user one. Set per async flow, so that parallel tests never share
    /// it.</summary>
    public static string? PathOverrideForTests { get => Override.Value; set => Override.Value = value; }
    static readonly AsyncLocal<string?> Override = new();

    static string DefaultPath() =>
        Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "ui-settings.json");

    static string Path_() => VibeMenuCardManager.Core.Backup.AppDataDir.Guard(PathOverrideForTests ?? DefaultPath());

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
