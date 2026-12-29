// Aether Card Manager, GPL-3.0-or-later.
// The three feedback forms and their fields: the same as the issue forms in .github/ISSUE_TEMPLATE.
namespace VibeMenuCardManager.UI;

public enum FeedbackKind { Bug, Feature, Ux }

/// <summary>Shows a field only while the field `Id` has one of `Values`.</summary>
public sealed record FeedbackWhen(string Id, string[] Values);

/// <param name="Id">The field's id in the issue form (.github/ISSUE_TEMPLATE).</param>
/// <param name="Choices">The options, exactly as in the form; null for text.</param>
/// <param name="Group">Its heading in "Your setup"; "" for one of the type's own fields.</param>
public sealed record FeedbackField(string Id, string Label, bool Required, bool Multi, string Placeholder, string[]? Choices = null,
                                   string Help = "", FeedbackWhen? When = null, string Group = "", bool Checks = false);

public sealed record FeedbackForm(FeedbackKind Kind, string Name, string Template, string Label, string TitlePrefix, string Intro,
                                  FeedbackField[] Fields, FeedbackField[] Setup)
{
    public IEnumerable<FeedbackField> All => Fields.Concat(Setup);
}

public static class FeedbackForms
{
    public static readonly string[] Places = ["The menu on the console", "The Card Manager", "Both"];
    public const string OtherModel = "Other (describe)";
    public const string ModelHelp = "Look at the console's shape (oval or round Power/Reset buttons) and the model number on the label underneath (e.g. MK-80000, HST-3200, HST-3220).";
    const string PhotoHint = "Optional: the photo's file name; drag it into the issue page";
    static readonly FeedbackField Photo = new("photo", "Photo or screenshot", false, false, PhotoHint);

    // Generated together with the three issue forms, which must say the same (FeedbackTests checks it).
    static FeedbackField[] SetupFields(FeedbackKind k) =>
    [
        new("saturn-model", "Saturn model", k == FeedbackKind.Bug || k == FeedbackKind.Ux, false, "Choose your console", ["Model 1 (oval buttons)", "Model 2 (round buttons)", "Japanese white", "Japanese grey", "Japanese skeleton", "Hi-Saturn (Hitachi)", "V-Saturn (Victor)", "Samsung Saturn", "Sega Saturn with a modded BIOS or region switch", "I don't know", "Other (describe)"], "Look at the console's shape (oval or round Power/Reset buttons) and the model number on the label underneath (e.g. MK-80000, HST-3200, HST-3220).", null, "Console"),
        new("saturn-model-other", "Other model (describe)", false, false, "What it is", null, "", new("saturn-model", ["Other (describe)"]), "Console"),
        new("model-number", "Model number from the label", false, false, "e.g. HST-3220", null, "", null, "Console"),
        new("console-region", "Console region", k == FeedbackKind.Bug, false, "Choose your console's region", ["Japan", "USA", "Europe", "Asia", "Brazil", "Korea", "I don't know"], "", null, "Console"),
        new("region-mod", "Region mod or switch", false, false, "", ["None", "Region switch", "Modchip", "Modded BIOS", "I don't know"], "", null, "Console"),
        new("hz-switch", "50/60 Hz switch", false, false, "", ["None", "50 Hz", "60 Hz", "I don't know"], "", null, "Console"),
        new("battery", "Internal battery last changed", false, false, "", ["Never / original", "Within a year", "1-3 years", "Over 3 years", "I don't know"], "", null, "Console health"),
        new("clock-prompt", "Does the console ask you to set the clock at power on?", false, false, "", ["Yes", "No"], "", null, "Console health"),
        new("psu", "Power supply", false, false, "", ["Original", "Original, recapped", "Aftermarket replacement PSU", "Step-down transformer only (Japanese console abroad)", "I don't know"], "", null, "Console health"),
        new("psu-name", "Replacement PSU (name or brand)", false, false, "e.g. a Saturn PSU replacement board", null, "", new("psu", ["Aftermarket replacement PSU"]), "Console health"),
        new("mods", "Console mods", false, false, "", ["None", "Recapped mainboard", "Region switch or modchip", "Modded BIOS / BIOS switch", "50/60 Hz switch", "RGB/video mod", "Quiet or replacement fan", "Clock battery holder mod", "ODE other than Satiator also installed", "Controller port or expansion mods", "Other"], "", null, "Console mods", Checks: true),
        new("mods-video", "RGB/video mod (name it)", false, false, "e.g. a built-in RGB or HDMI kit", null, "", new("mods", ["RGB/video mod"]), "Console mods"),
        new("mods-ode", "Other ODE installed", false, false, "", ["Fenrir", "Rhea/Phoebe", "MODE", "Other"], "", new("mods", ["ODE other than Satiator also installed"]), "Console mods"),
        new("mods-other", "Other mods (describe)", false, false, "", null, "", new("mods", ["Other"]), "Console mods"),
        new("cart", "Cartridge slot", false, false, "", ["None", "1MB RAM", "4MB RAM", "Backup memory cart", "Action Replay / Pro Action Replay", "NetLink modem", "Other (describe)"], "", null, "Cartridge slot"),
        new("cart-backup-size", "Backup memory cart size", false, false, "e.g. 4 Mbit", null, "", new("cart", ["Backup memory cart"]), "Cartridge slot"),
        new("cart-ar", "Action Replay", false, false, "", ["Stock", "Flashed with Pseudo Saturn Kai", "4-in-1", "Other"], "", new("cart", ["Action Replay / Pro Action Replay"]), "Cartridge slot"),
        new("cart-other", "Other cartridge (describe)", false, false, "", null, "", new("cart", ["Other (describe)"]), "Cartridge slot"),
        new("port1", "Port 1", false, false, "Choose the device", ["None", "Standard pad (Model 1 style)", "Standard pad (Model 2 / Japanese style)", "3D Control Pad", "Arcade Racer", "Mission Stick", "Virtua Gun / Stunner", "Shuttle Mouse", "Keyboard (NetLink)", "Multitap (6 Player)", "Wireless pad", "Third-party pad", "USB adapter / other"], "", null, "Controller ports"),
        new("port1-3d-mode", "Port 1: 3D Control Pad mode switch", false, false, "", ["Analog (○)", "Digital (+)", "I don't know"], "", new("port1", ["3D Control Pad"]), "Controller ports"),
        new("port1-stick", "Port 1: Mission Stick", false, false, "", ["Single", "Dual"], "", new("port1", ["Mission Stick"]), "Controller ports"),
        new("port1-tap-count", "Port 1: controllers on the multitap", false, false, "", ["1", "2", "3", "4", "5", "6"], "", new("port1", ["Multitap (6 Player)"]), "Controller ports"),
        new("port1-tap-types", "Port 1: the multitap's controllers", false, false, "e.g. 4 standard pads, 1 3D Control Pad", null, "", new("port1", ["Multitap (6 Player)"]), "Controller ports"),
        new("port1-name", "Port 1: which one", false, false, "e.g. 8BitDo M30 2.4G, Retro-Bit", null, "", new("port1", ["Third-party pad", "USB adapter / other"]), "Controller ports"),
        new("port2", "Port 2", false, false, "Choose the device", ["None", "Standard pad (Model 1 style)", "Standard pad (Model 2 / Japanese style)", "3D Control Pad", "Arcade Racer", "Mission Stick", "Virtua Gun / Stunner", "Shuttle Mouse", "Keyboard (NetLink)", "Multitap (6 Player)", "Wireless pad", "Third-party pad", "USB adapter / other"], "", null, "Controller ports"),
        new("port2-3d-mode", "Port 2: 3D Control Pad mode switch", false, false, "", ["Analog (○)", "Digital (+)", "I don't know"], "", new("port2", ["3D Control Pad"]), "Controller ports"),
        new("port2-stick", "Port 2: Mission Stick", false, false, "", ["Single", "Dual"], "", new("port2", ["Mission Stick"]), "Controller ports"),
        new("port2-tap-count", "Port 2: controllers on the multitap", false, false, "", ["1", "2", "3", "4", "5", "6"], "", new("port2", ["Multitap (6 Player)"]), "Controller ports"),
        new("port2-tap-types", "Port 2: the multitap's controllers", false, false, "e.g. 4 standard pads, 1 3D Control Pad", null, "", new("port2", ["Multitap (6 Player)"]), "Controller ports"),
        new("port2-name", "Port 2: which one", false, false, "e.g. 8BitDo M30 2.4G, Retro-Bit", null, "", new("port2", ["Third-party pad", "USB adapter / other"]), "Controller ports"),
        new("link-cable", "Link cable (Taisen / Communication cable) connected", false, false, "", ["Yes", "No"], "", null, "Link and online"),
        new("netlink", "Modem", false, false, "", ["None", "US NetLink Modem"], "", null, "Link and online"),
        new("video-cable", "Video cable", false, false, "", ["Composite", "S-Video", "RGB SCART", "Component (via transcoder)", "Other"], "", null, "Video"),
        new("scaler", "Through an upscaler or scaler?", false, false, "", ["None", "RetroTINK", "OSSC", "Framemeister", "Morph", "Other"], "", null, "Video"),
        new("display", "Display", false, false, "", ["CRT", "Flat TV", "Monitor"], "", null, "Video"),
        new("satiator-firmware", "Satiator firmware", k == FeedbackKind.Bug, false, "e.g. FW163", null, "The version Aether's diagnostics page shows, e.g. FW163.", null, "Satiator and card"),
        new("card", "SD card", false, true, "Filled in from the open card", null, "", null, "Satiator and card"),
        .. (k is FeedbackKind.Bug or FeedbackKind.Ux ? new FeedbackField[] { new("game", "Which game?", false, false, "Pick a game from the open card", [], "", null, "Which game?") } : []),
        .. (k is FeedbackKind.Bug or FeedbackKind.Ux ? new FeedbackField[] { new("game-details", "The game and its Launch Options", false, true, "Filled in when you pick a game", null, "", null, "Which game?") } : []),
    ];
    // end of the generated part

    public static readonly FeedbackForm Bug = new(FeedbackKind.Bug, "Bug", "bug.yml", "bug", "[Bug] ", "Something doesn't work as it should.",
    [
        new("what-happened", "What happened?", true, true, "The menu froze after I picked a game..."),
        new("expected", "What did you expect?", true, true, "The game should start."),
        new("steps", "Steps to reproduce", true, true, "1. Open the Favorites view\n2. Pick NiGHTS\n3. ..."),
        Photo,
    ], SetupFields(FeedbackKind.Bug));

    public static readonly FeedbackForm Feature = new(FeedbackKind.Feature, "Feature request", "feature.yml", "enhancement", "[Feature] ",
        "Something you'd like Aether or the Card Manager to do.",
    [
        new("wish", "What would you like?", true, true, "Let me sort the list by release year..."),
        new("why", "Why? What problem does it solve?", true, true, "With 700 games I can't find the ones from one year."),
        new("where", "Where does it fit?", true, false, "Choose where", Places),
        new("example", "An example or reference", false, true, "Optional: another menu or app that does this, a sketch, a link"),
    ], SetupFields(FeedbackKind.Feature));

    public static readonly FeedbackForm Ux = new(FeedbackKind.Ux, "User experience issue", "ux.yml", "ux", "[UX] ",
        "Something works, but felt wrong, slow or confusing.",
    [
        new("where", "Where? (screen or feature)", true, false, "e.g. Launch Options, the Card Manager's Covers view"),
        new("what-felt-wrong", "What felt wrong or confusing?", true, true, "I couldn't tell which save slot was in use."),
        new("prefer", "What did you expect, or would you prefer?", true, true, "The slot in use highlighted."),
        Photo,
    ], SetupFields(FeedbackKind.Ux));

    public static readonly FeedbackForm[] All = [Bug, Feature, Ux];
    public static FeedbackForm For(FeedbackKind k) => All.Single(f => f.Kind == k);

    /// <summary>True when the field applies with the other fields' values.</summary>
    public static bool Shown(FeedbackField f, Func<string, string> value) =>
        f.When is not { } w || value(w.Id).Split("; ", StringSplitOptions.RemoveEmptyEntries).Intersect(w.Values).Any();
}
