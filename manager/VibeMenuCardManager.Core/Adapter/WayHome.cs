// Aether Card Manager, GPL-3.0-or-later.
// How the player gets out without WiFi, Bluetooth or a cable when the new firmware misbehaves: a number of short starts, counted by
// what is on the adapter. The number belongs to the firmware, so it goes by the name in the firmware's signed text.
namespace VibeMenuCardManager.Core.Adapter;

public sealed record WayHome(int Starts, string Word, string Then)
{
    /// <summary>Null for a firmware this Card Manager doesn't know: it isn't installed then.</summary>
    public static WayHome? For(string project) => project switch
    {
        "aether-wifi-adapter" => new(5, "five", "BlueRetro is back"),
        "aether-wifi-adapter-one" => new(3, "three", "your firmware 0.2.0 is back"),
        _ => null,
    };

    public string Text => $"If something goes wrong: switch the Saturn on for 5 seconds and off for 5 seconds, {Word} times. Then leave it on for a minute: {Then}.\n"
                          + "Otherwise leave it on for at least 20 seconds each time.";
}
