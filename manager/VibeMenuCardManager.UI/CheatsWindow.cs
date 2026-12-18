// Aether Card Manager, GPL-3.0-or-later.
// "Cheats…": one game's cheats with the console editor's rules (Core.Formats.CheatEditor, menu/launcher/chedit.c):
// switch any cheat on or off within the slots a launch takes; add a cheat (its name, then its first code); rename,
// delete and edit the codes of your own cheats (Kai's are read only); a code is ADDRESS:VALUE:TYPE and is refused with
// the console's reason. Deleting asks twice, as on the console. A variant cheat (CHEATS.PAK version 3: one cheat for a
// family of characters, items or values) shows "N on ›" and its checklist beside the list: tick any number (within the
// slots), an Amount for each ticked one where the cheat sets a count (1, 10, 50, 99 or the list's own), Search, Tick
// all / Clear -- as the console's checklist.
// Done stages the record (one Ctrl+Z); it is written into CHEATS.PAK at Save changes.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed class CheatsWindow : Window
{
    readonly bool _readOnly;
    int _armed = -1, _armedCode = -1;
    public CheatRecord Record { get; private set; }
    /// <summary>The record when Done was pressed with a change (null: cancelled or nothing changed).</summary>
    public CheatRecord? Result { get; private set; }
    readonly CheatRecord _start;

    public readonly ListBox CheatList = new();
    public readonly ListBox CodeList = new() { MinHeight = 60 };
    public readonly TextBlock SlotsText = new() { FontWeight = FontWeight.SemiBold };
    public readonly TextBlock Message = new() { TextWrapping = TextWrapping.Wrap };
    public readonly TextBox NameBox = new() { PlaceholderText = "Cheat name", MaxLength = CheatPak.MaxName };
    public readonly TextBox CodeBox = new() { PlaceholderText = "06xxxxxx:VVVV:TT", Width = 180 };
    public readonly Button AddCheatButton = new() { Content = "Add cheat" };
    public readonly Button RenameButton = new() { Content = "Rename" };
    public readonly Button DeleteButton = new() { Content = "Delete cheat" };
    public readonly Button AddCodeButton = new() { Content = "Add code" };
    public readonly Button EditCodeButton = new() { Content = "Change code" };
    public readonly Button DeleteCodeButton = new() { Content = "Delete code" };
    public readonly Button DoneButton = new() { Content = "Done (written on Save changes)", Classes = { "primary" } };
    /// <summary>The selected family's checklist: a row a variant (a tick, and an Amount where it has them).</summary>
    public readonly ListBox VariantList = new();
    public readonly TextBox SearchBox = new() { PlaceholderText = "Item name", Width = 180 };
    public readonly Button TickAllButton = new() { Content = "Tick all" };
    public readonly Button ClearButton = new() { Content = "Clear" };
    public readonly TextBlock ChecklistTitle = new() { FontSize = 16, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    /// <summary>The checklist beside the list (shown for a variant family).</summary>
    public readonly Border Checklist = new() { Width = 380, Margin = new Thickness(0, 0, 16, 0), IsVisible = false };
    /// <summary>The edit panel under the list (name, code, the codes, Done).</summary>
    public readonly Panel EditPanel;
    bool _showing;

    public CheatsWindow(string gameTitle, string key, CheatRecord record, bool readOnly, string? readOnlyWhy = null)
    {
        _start = Record = record;
        _readOnly = readOnly;
        Title = $"Cheats — {gameTitle}";
        Width = 760; Height = 640; MinWidth = 600; MinHeight = 600;
        AppTheme.ApplyToWindow(this);
        AppTheme.ApplyToList(CheatList);
        AppTheme.ApplyToList(CodeList);
        CheatList.SelectionChanged += (_, _) => { _armed = -1; ShowCodes(); };
        CodeList.SelectionChanged += (_, _) => { _armedCode = -1; if (CodeList.SelectedIndex >= 0 && Selected is Cheat c) CodeBox.Text = CheatEditor.CodeText(c.Codes[CodeList.SelectedIndex]); };
        AddCheatButton.Click += (_, _) => AddCheat(NameBox.Text ?? "", CodeBox.Text ?? "");
        RenameButton.Click += (_, _) => Rename(NameBox.Text ?? "");
        DeleteButton.Click += (_, _) => DeleteCheat();
        AddCodeButton.Click += (_, _) => PutCode(CodeBox.Text ?? "", add: true);
        EditCodeButton.Click += (_, _) => PutCode(CodeBox.Text ?? "", add: false);
        DeleteCodeButton.Click += (_, _) => DeleteCode();
        DoneButton.Click += (_, _) => { Done(); Close(); };
        SearchBox.PropertyChanged += (_, e) => { if (e.Property == TextBox.TextProperty) ShowCodes(); };
        TickAllButton.Click += (_, _) => TickAll(true);
        ClearButton.Click += (_, _) => TickAll(false);
        // 2026-11-30 (user report): grids, not docks -- at 760x640 the docked checklist (its list's MinHeight 200) was
        // arranged past its slot over the edit panel. Its rows: title + search, the items (they scroll), the buttons.
        Checklist.Child = new Grid { RowDefinitions = new RowDefinitions("Auto,*,Auto"), Children =
        {
            new StackPanel { Spacing = 6, Margin = new Thickness(0, 0, 0, 6), Children =
            {
                ChecklistTitle,
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { new TextBlock { Text = "Search", VerticalAlignment = VerticalAlignment.Center }, SearchBox } },
            } },
            VariantList.Also(v => Grid.SetRow(v, 1)),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Margin = new Thickness(0, 6, 0, 0), [Grid.RowProperty] = 2, Children =
            {
                TickAllButton, ClearButton,
                new TextBlock { Text = "Saved on Save changes", VerticalAlignment = VerticalAlignment.Center, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            } },
        } };
        AppTheme.ApplyToList(VariantList);
        var cancel = new Button { Content = "Cancel" };
        cancel.Click += (_, _) => Close();

        var head = new StackPanel { Margin = new Thickness(16, 12), Spacing = 4, Children =
        {
            new TextBlock { Text = gameTitle, FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap },
            new TextBlock { Text = $"{key} · tick a cheat to switch it on. Kai's cheats are read only; yours (✎) can be edited.",
                            [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextWrapping = TextWrapping.Wrap },
            SlotsText,
        } };
        if (readOnly) head.Children.Add(new TextBlock { Text = "Read only: " + (readOnlyWhy ?? "this card's CHEATS.PAK does not read"), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"), TextWrapping = TextWrapping.Wrap });
        // the edit panel: its rows fixed but the codes list, which takes what height is left (at least 60 px)
        EditPanel = new Grid { RowDefinitions = new RowDefinitions("Auto,Auto,Auto,*,Auto,Auto,Auto"), RowSpacing = 8, Margin = new Thickness(16, 8),
                               ClipToBounds = true, [Grid.RowProperty] = 2, Children =
        {
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { new TextBlock { Text = "Name", VerticalAlignment = VerticalAlignment.Center, Width = 44 }, NameBox.Also(n => n.Width = 300), RenameButton } },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, [Grid.RowProperty] = 1, Children = { new TextBlock { Text = "Code", VerticalAlignment = VerticalAlignment.Center, Width = 44 }, CodeBox, AddCheatButton, AddCodeButton, EditCodeButton } },
            new TextBlock { Text = "Type: 00 written once at boot · 01 16-bit · 03 8-bit · 0D only if", FontSize = 11, [Grid.RowProperty] = 2, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            CodeList.Also(c => Grid.SetRow(c, 3)),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, [Grid.RowProperty] = 4, Children = { DeleteButton, DeleteCodeButton } },
            Message.Also(m => Grid.SetRow(m, 5)),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, [Grid.RowProperty] = 6, Children = { cancel, DoneButton } },
        } };
        // head; the cheat list with the checklist beside it (at least 160 px, clipped: a wrapped title never reaches
        // the edit panel); the edit panel. Grid rows never overlap, and MinHeight keeps every row its minimum.
        var middle = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto"), ClipToBounds = true, [Grid.RowProperty] = 1, Children =
        {
            new Border { Margin = new Thickness(16, 0), Child = CheatList },
            Checklist.Also(c => Grid.SetColumn(c, 1)),
        } };
        Content = new Grid { RowDefinitions = new RowDefinitions("Auto,5*,6*"), Children = { head, middle, EditPanel } }
            .Also(g => { g.RowDefinitions[1].MinHeight = 160; g.RowDefinitions[2].MinHeight = 280; });
        ShowList();
    }

    Cheat? Selected => CheatList.SelectedIndex is int i and >= 0 && i < Record.Cheats.Count ? Record.Cheats[i] : null;

    void Say(string s, bool bad = true)
    {
        Message.Text = s;
        Message[!TextBlock.ForegroundProperty] = AppTheme.Dyn(bad ? "Warn" : "Muted");
    }

    bool Try(Func<CheatRecord> f, int select = -1)
    {
        if (_readOnly) { Say("Read only: nothing can be changed."); return false; }
        try { Record = f(); }
        catch (CheatEditException e) { Say(e.Message); return false; }
        int keep = select >= 0 ? select : CheatList.SelectedIndex;
        ShowList();
        if (keep >= 0 && keep < Record.Cheats.Count) CheatList.SelectedIndex = keep;
        Say("", bad: false);
        return true;
    }

    void ShowList()
    {
        var items = new List<Control>();
        for (int i = 0; i < Record.Cheats.Count; i++)
        {
            var c = Record.Cheats[i];
            int at = i;
            if ((c.Flags & CheatPak.CHeader) != 0)
            {
                items.Add(new TextBlock { Text = c.Name, FontWeight = FontWeight.Bold, Margin = new Thickness(4, 6, 0, 2), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
                continue;
            }
            if (c.Variants != null)
            {   // a family: "Name · N on ›", its checklist beside the list when selected
                items.Add(new TextBlock { Text = $"{c.Name}   ·   {c.Variants.Count(v => v.On)} on ›", Margin = new Thickness(4, 4, 0, 4) });
                continue;
            }
            if ((c.Flags & CheatPak.CReq) != 0)
            {   // required: on with any other cheat (the console's "Auto"), never switched
                items.Add(new TextBlock { Text = $"{c.Name}   ·   on with any other cheat", Margin = new Thickness(4, 4, 0, 4), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
                continue;
            }
            var box = new CheckBox { IsChecked = c.On, IsEnabled = !_readOnly,
                                     Content = $"{c.Name}{((c.Flags & CheatPak.CUser) != 0 ? "  ✎" : "")}   ·   {c.Codes.Count} code{(c.Codes.Count == 1 ? "" : "s")}" };
            box.IsCheckedChanged += (_, _) => { if (box.IsChecked != Record.Cheats[at].On && !Toggle(at)) box.IsChecked = Record.Cheats[at].On; };
            items.Add(box);
        }
        CheatList.ItemsSource = items;
        SlotsText.Text = CheatEditor.Slots(Record);
        ShowCodes();
    }

    void ShowCodes()
    {
        var c = Selected;
        bool user = c != null && (c.Flags & CheatPak.CUser) != 0 && !_readOnly;
        CodeList.ItemsSource = c?.Codes.Select(CheatEditor.CodeText).ToList() ?? [];
        if (c != null && (c.Flags & CheatPak.CHeader) == 0) NameBox.Text = c.Name;
        RenameButton.IsEnabled = DeleteButton.IsEnabled = AddCodeButton.IsEnabled = EditCodeButton.IsEnabled = DeleteCodeButton.IsEnabled = user;
        AddCheatButton.IsEnabled = !_readOnly;
        DoneButton.IsEnabled = !_readOnly;
        _showing = true;
        var ticks = new List<Control>();
        string q = (SearchBox.Text ?? "").Trim();
        if (c?.Variants is { } vs)
            for (int v = 0; v < vs.Count; v++)
            {
                int at = v;
                string name = vs[v].Label ?? $"#{v + 1}";
                if (q.Length > 0 && !name.Contains(q, StringComparison.OrdinalIgnoreCase)) continue;
                var box = new CheckBox { IsChecked = vs[v].On, IsEnabled = !_readOnly, Content = name, Tag = v };
                box.IsCheckedChanged += (_, _) =>
                {
                    if (_showing || Selected?.Variants is not { } now || box.IsChecked == now[at].On) return;
                    if (!TickVariant(at, box.IsChecked == true)) box.IsChecked = now[at].On;
                };
                Control amount = new TextBlock { Text = "—", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center };
                if (c.HasAmounts && vs[v].On)
                {
                    var choices = CheatEditor.AmountChoices(c, v);
                    var combo = new ComboBox { ItemsSource = choices.Select(x => x.Value.ToString()).ToList(), IsEnabled = !_readOnly, MinWidth = 70,
                                               SelectedIndex = Math.Max(0, choices.FindIndex(x => x.Index == vs[v].Amount)) };
                    if (choices.FindIndex(x => x.Index == vs[v].Amount) < 0)         // the source's value, as one of them
                        combo.SelectedIndex = choices.FindIndex(x => x.Index == 0);
                    combo.SelectionChanged += (_, _) =>
                    {
                        if (_showing || combo.SelectedIndex < 0) return;
                        SetAmount(at, choices[combo.SelectedIndex].Index);
                    };
                    amount = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children =
                        { new TextBlock { Text = "Amount", VerticalAlignment = VerticalAlignment.Center, FontSize = 11, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") }, combo } };
                }
                else if (!c.HasAmounts) amount = new TextBlock();
                var row = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto") };
                Grid.SetColumn(amount, 1);
                row.Children.Add(box);
                row.Children.Add(amount);
                ticks.Add(row);
            }
        VariantList.ItemsSource = ticks;
        Checklist.IsVisible = c?.Variants != null;
        if (c?.Variants is { } vv)
            ChecklistTitle.Text = $"{c.Name}  ·  {vv.Count(v => v.On)} on  ·  {Math.Max(0, CheatEditor.Cap(Record) - CheatEditor.Active(Record))} codes left";
        TickAllButton.IsEnabled = ClearButton.IsEnabled = !_readOnly && c?.Variants != null;
        _showing = false;
    }

    // ---- the operations (the buttons call these; tests call them directly) ----

    public bool Toggle(int i) => Try(() => CheatEditor.Toggle(Record, i), i);

    /// <summary>The selected family's variant v's amount becomes the choice a (an index into CheatPak.Amounts).</summary>
    public bool SetAmount(int v, int a) =>
        CheatList.SelectedIndex is int i and >= 0 && Try(() => CheatEditor.SetAmount(Record, i, v, a), i);

    /// <summary>Tick all (in order, while the slots last) or clear the selected family.</summary>
    public bool TickAll(bool on) =>
        CheatList.SelectedIndex is int i and >= 0 && Try(() => CheatEditor.TickAll(Record, i, on, ShownVariants()), i);

    /// <summary>The variants the checklist shows (the Search filter applied), in order.</summary>
    List<int> ShownVariants() => [.. ((IEnumerable<Control>?)VariantList.ItemsSource ?? [])
        .Select(row => row is Grid g && g.Children.OfType<CheckBox>().FirstOrDefault() is { Tag: int v } ? v : -1).Where(v => v >= 0)];

    /// <summary>The selected variant cheat's variant v ticked or not (the console's A), within the slots.</summary>
    public bool TickVariant(int v, bool on) =>
        CheatList.SelectedIndex is int i and >= 0 && Try(() => CheatEditor.TickVariant(Record, i, v, on), i);

    public bool AddCheat(string name, string code)
    {
        if (CheatEditor.ParseCode(code, out var why) is not { } c) { Say(why!); return false; }
        return Try(() => CheatEditor.Add(Record, name, c), Record.Cheats.Count);
    }

    public bool Rename(string name) => CheatList.SelectedIndex is int i and >= 0 && Try(() => CheatEditor.Rename(Record, i, name));

    /// <summary>Asks twice, as the console's Z does: the first press only arms it.</summary>
    public bool DeleteCheat()
    {
        if (CheatList.SelectedIndex is not (int i and >= 0)) return false;
        if (_armed != i) { _armed = i; Say("Press Delete cheat again to delete it."); return false; }
        _armed = -1;
        return Try(() => CheatEditor.Delete(Record, i), Math.Max(0, i - 1));
    }

    public bool PutCode(string code, bool add)
    {
        if (CheatList.SelectedIndex is not (int i and >= 0) || Selected is not Cheat c) return false;
        if (CheatEditor.ParseCode(code, out var why) is not { } v) { Say(why!); return false; }
        int k = add ? c.Codes.Count : CodeList.SelectedIndex;
        if (k < 0) { Say("Pick a code to change."); return false; }
        bool ok = Try(() => CheatEditor.PutCode(Record, i, k, v));
        if (ok) CodeList.SelectedIndex = k;
        return ok;
    }

    public bool DeleteCode()
    {
        if (CheatList.SelectedIndex is not (int i and >= 0) || CodeList.SelectedIndex is not (int k and >= 0)) return false;
        if (_armedCode != k) { _armedCode = k; Say("Press Delete code again to delete it."); return false; }
        _armedCode = -1;
        return Try(() => CheatEditor.DeleteCode(Record, i, k));
    }

    public void Done()
    {
        if (!_readOnly && !CheatPak.EncodeRecord(Record).AsSpan().SequenceEqual(CheatPak.EncodeRecord(_start))) Result = Record;
    }
}
