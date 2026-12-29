// Aether Card Manager, GPL-3.0-or-later.
// One setting of the menu, as MenuSettings.List.cs has them from contract/settings.json.
namespace VibeMenuCardManager.Core.Formats;

public enum SettingKind { Text, Switch, Choice, Number, Regions, Button }

/// <summary>Value: as in the file. Number: what MenuSettings keeps for it. Label: in the window; null: not offered there.</summary>
public sealed record SettingChoice(string Value, int Number, string? Label);

public sealed class Setting
{
    public static readonly IReadOnlyList<SettingChoice> OffOn = [new("off", 0, "Off"), new("on", 1, "On")];

    public string Key { get; }
    public SettingKind Kind { get; }
    /// <summary>The value in a MenuSettings as a number, and the settings with another one; a text has GetText and SetText.</summary>
    public Func<MenuSettings, int> Get { get; } = _ => 0;
    public Func<MenuSettings, int, MenuSettings> Set { get; } = (s, _) => s;
    public Func<MenuSettings, string> GetText { get; } = _ => "";
    public Func<MenuSettings, string, MenuSettings> SetText { get; } = (s, _) => s;
    public int Default { get; init; }
    public int Min { get; init; }
    /// <summary>A number's highest value; a text's length.</summary>
    public int Max { get; init; }
    public IReadOnlyList<SettingChoice> Choices { get; init; } = OffOn;
    /// <summary>The menu names the key when its value is one it does not know.</summary>
    public bool Reported { get; init; }
    public bool OnlyWhenOn { get; init; }
    /// <summary>Its section in the window; null: no row of its own.</summary>
    public string? Section { get; init; }
    public string Label { get; init; } = "";
    public string? Tip { get; init; }

    public Setting(string key, SettingKind kind, Func<MenuSettings, int> get, Func<MenuSettings, int, MenuSettings> set)
        => (Key, Kind, Get, Set) = (key, kind, get, set);

    public Setting(string key, SettingKind kind, Func<MenuSettings, string> get, Func<MenuSettings, string, MenuSettings> set)
        => (Key, Kind, GetText, SetText) = (key, kind, get, set);

    /// <summary>The choice that is kept as this number; the default's when none is.</summary>
    public SettingChoice ChoiceOf(int number)
        => Choices.FirstOrDefault(c => c.Number == number) ?? Choices.First(c => c.Number == Default);
}
