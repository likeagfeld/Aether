// Aether Card Manager, GPL-3.0-or-later.
// AppTheme: the theme as resources, our own "Aether.*" keys and Fluent's.
using Avalonia.Controls;
using Avalonia.Media;
using Avalonia.Media.Immutable;

namespace VibeMenuCardManager.UI;

public static partial class AppTheme
{
    internal static ResourceDictionary BuildResources(Palette palette)
    {
        var resources = new ResourceDictionary();
        foreach (var color in typeof(Palette).GetProperties())
        {
            if (color.Name == nameof(Palette.Kind)) continue;
            resources["Aether." + color.Name] = color.GetValue(palette);
        }
        resources["Aether.IsDark"] = palette.Kind == ThemeKind.Dark;
        resources["Aether.IsLight"] = palette.Kind == ThemeKind.Light;
        resources["Aether.Clear"] = Brushes.Transparent;
        new FluentColors(resources, palette).SetAll();
        return resources;
    }

    /// <summary>Fluent sets the colors of states (hover, pressed, disabled) with a priority no plain style can beat, so its
    /// own resource keys are replaced. Check a key's exact spelling: a wrong one does nothing and gives no error.</summary>
    sealed class FluentColors(ResourceDictionary resources, Palette palette)
    {
        public void SetAll()
        {
            TextBoxes();
            Buttons();
            ToggleButtons();
            ComboBoxes();
            CheckBoxes();
            ToggleSwitches();
            Expanders();
            MenusAndToolTips();
            ScrollBars();
        }

        void Set(IBrush brush, params string[] keys) { foreach (var k in keys) resources[k] = brush; }

        void TextBoxes()
        {
            Set(palette.Text, "TextControlForeground", "TextControlForegroundPointerOver", "TextControlForegroundFocused");
            Set(palette.Disabled, "TextControlForegroundDisabled", "TextControlPlaceholderForegroundDisabled");
            Set(palette.Watermark, "TextControlPlaceholderForeground", "TextControlPlaceholderForegroundPointerOver", "TextControlPlaceholderForegroundFocused");
            Set(palette.FieldBorder, "TextControlBorderBrush");
            Set(palette.FieldBorderHover, "TextControlBorderBrushPointerOver");
            Set(palette.Acc, "TextControlBorderBrushFocused");
            Set(palette.Line, "TextControlBorderBrushDisabled");
            Set(palette.FieldBg, "TextControlBackground");
            Set(palette.FieldBgHover, "TextControlBackgroundPointerOver");
            Set(palette.FieldBgFocused, "TextControlBackgroundFocused");
            Set(palette.FieldBgDisabled, "TextControlBackgroundDisabled");
            Set(palette.Muted, "TextControlButtonForeground", "TextControlButtonForegroundPointerOver", "TextControlButtonForegroundPressed");
            resources["TextControlPlaceholderOpacity"] = 1.0;   // Fluent would fade the already dim color once more
            resources["TextControlSelectionHighlightColor"] = palette.Kind == ThemeKind.Dark ? Palettes.Solid(0xff2f6fc4) : Palettes.Solid(0xffb9d4f5);
        }

        void Buttons()
        {
            Set(palette.Text, "ButtonForeground", "ButtonForegroundPointerOver", "ButtonForegroundPressed");
            Set(palette.Disabled, "ButtonForegroundDisabled");
            Set(palette.ButtonBg, "ButtonBackground");
            Set(palette.FieldBgDisabled, "ButtonBackgroundDisabled");
            Set(palette.HoverOverlay, "ButtonBackgroundPointerOver");
            Set(palette.PressedOverlay, "ButtonBackgroundPressed");
            Set(palette.Line, "ButtonBorderBrush", "ButtonBorderBrushDisabled");
            Set(palette.FieldBorderHover, "ButtonBorderBrushPointerOver", "ButtonBorderBrushPressed");
        }

        void ToggleButtons()
        {
            Set(palette.Text, "ToggleButtonForeground", "ToggleButtonForegroundPointerOver", "ToggleButtonForegroundPressed",
                "ToggleButtonForegroundIndeterminate", "ToggleButtonForegroundIndeterminatePointerOver", "ToggleButtonForegroundIndeterminatePressed");
            Set(palette.Disabled, "ToggleButtonForegroundDisabled", "ToggleButtonForegroundCheckedDisabled", "ToggleButtonForegroundIndeterminateDisabled");
            Set(palette.ToggleOnFg, "ToggleButtonForegroundChecked", "ToggleButtonForegroundCheckedPointerOver", "ToggleButtonForegroundCheckedPressed");
            Set(palette.FieldBgDisabled, "ToggleButtonBackgroundDisabled", "ToggleButtonBackgroundCheckedDisabled");
            Set(palette.ButtonBg, "ToggleButtonBackground",
                "ToggleButtonBackgroundIndeterminate", "ToggleButtonBackgroundIndeterminateDisabled");
            Set(palette.HoverOverlay, "ToggleButtonBackgroundPointerOver", "ToggleButtonBackgroundIndeterminatePointerOver");
            Set(palette.PressedOverlay, "ToggleButtonBackgroundPressed", "ToggleButtonBackgroundIndeterminatePressed");
            Set(palette.ToggleOnBg, "ToggleButtonBackgroundChecked", "ToggleButtonBackgroundCheckedPressed");
            Set(palette.ToggleOnBgHover, "ToggleButtonBackgroundCheckedPointerOver");
            Set(palette.Line, "ToggleButtonBorderBrush", "ToggleButtonBorderBrushDisabled", "ToggleButtonBorderBrushCheckedDisabled",
                "ToggleButtonBorderBrushIndeterminate", "ToggleButtonBorderBrushIndeterminateDisabled");
            Set(palette.FieldBorderHover, "ToggleButtonBorderBrushPointerOver", "ToggleButtonBorderBrushPressed",
                "ToggleButtonBorderBrushIndeterminatePointerOver", "ToggleButtonBorderBrushIndeterminatePressed");
            Set(palette.ToggleOnBg, "ToggleButtonBorderBrushChecked", "ToggleButtonBorderBrushCheckedPointerOver", "ToggleButtonBorderBrushCheckedPressed");
        }

        void ComboBoxes()
        {
            Set(palette.Text, "ComboBoxForeground", "ComboBoxForegroundFocused", "ComboBoxForegroundFocusedPressed");
            Set(palette.Disabled, "ComboBoxForegroundDisabled", "ComboBoxDropDownGlyphForegroundDisabled");
            Set(palette.Watermark, "ComboBoxPlaceHolderForeground", "ComboBoxPlaceHolderForegroundFocusedPressed");
            Set(palette.FieldBorder, "ComboBoxBorderBrush", "ComboBoxBackgroundBorderBrushUnfocused");
            Set(palette.FieldBorderHover, "ComboBoxBorderBrushPointerOver", "ComboBoxBorderBrushPressed");
            Set(palette.Acc, "ComboBoxBackgroundBorderBrushFocused");
            Set(palette.Line, "ComboBoxBorderBrushDisabled");
            Set(palette.FieldBg, "ComboBoxBackground", "ComboBoxBackgroundUnfocused");
            Set(palette.FieldBgDisabled, "ComboBoxBackgroundDisabled");
            Set(palette.FieldBgHover, "ComboBoxBackgroundPointerOver");
            Set(palette.PressedOverlay, "ComboBoxBackgroundPressed");
            Set(palette.Muted, "ComboBoxDropDownGlyphForeground", "ComboBoxDropDownGlyphForegroundFocused", "ComboBoxDropDownGlyphForegroundFocusedPressed");
            Set(palette.PopupBg, "ComboBoxDropDownBackground");
            Set(palette.Line, "ComboBoxDropDownBorderBrush");
            Set(palette.Text, "ComboBoxItemForeground", "ComboBoxItemForegroundPointerOver", "ComboBoxItemForegroundPressed",
                "ComboBoxItemForegroundSelected", "ComboBoxItemForegroundSelectedPointerOver", "ComboBoxItemForegroundSelectedPressed");
            Set(palette.Disabled, "ComboBoxItemForegroundDisabled", "ComboBoxItemForegroundSelectedDisabled");
            Set(Brushes.Transparent, "ComboBoxItemBackground", "ComboBoxItemBackgroundDisabled");
            Set(palette.HoverOverlay, "ComboBoxItemBackgroundPointerOver");
            Set(palette.PressedOverlay, "ComboBoxItemBackgroundPressed");
            Set(palette.SelectionSolid, "ComboBoxItemBackgroundSelected", "ComboBoxItemBackgroundSelectedPressed", "ComboBoxItemBackgroundSelectedDisabled");
            Set(palette.SelectionSolidHover, "ComboBoxItemBackgroundSelectedPointerOver");
        }

        void CheckBoxes()
        {
            Set(palette.Text, "CheckBoxForegroundUnchecked", "CheckBoxForegroundUncheckedPointerOver", "CheckBoxForegroundUncheckedPressed",
                "CheckBoxForegroundChecked", "CheckBoxForegroundCheckedPointerOver", "CheckBoxForegroundCheckedPressed",
                "CheckBoxForegroundIndeterminate", "CheckBoxForegroundIndeterminatePointerOver", "CheckBoxForegroundIndeterminatePressed");
            Set(palette.Disabled, "CheckBoxForegroundUncheckedDisabled", "CheckBoxForegroundCheckedDisabled", "CheckBoxForegroundIndeterminateDisabled");
            Set(palette.Kind == ThemeKind.Dark ? palette.Muted : palette.FieldBorder, "CheckBoxCheckBackgroundStrokeUnchecked");
            Set(palette.FieldBorderHover, "CheckBoxCheckBackgroundStrokeUncheckedPointerOver", "CheckBoxCheckBackgroundStrokeUncheckedPressed");
            Set(palette.FieldBg, "CheckBoxCheckBackgroundFillUnchecked");
            Set(palette.FieldBgHover, "CheckBoxCheckBackgroundFillUncheckedPointerOver");
            Set(palette.ToggleOnBg, "CheckBoxCheckBackgroundFillChecked", "CheckBoxCheckBackgroundFillCheckedPressed",
                "CheckBoxCheckBackgroundStrokeCheckedPointerOver", "CheckBoxCheckBackgroundStrokeCheckedPressed");
            Set(palette.ToggleOnBgHover, "CheckBoxCheckBackgroundFillCheckedPointerOver");
            Set(palette.ToggleOnFg, "CheckBoxCheckGlyphForegroundChecked", "CheckBoxCheckGlyphForegroundCheckedPointerOver", "CheckBoxCheckGlyphForegroundCheckedPressed");
        }

        void ToggleSwitches()
        {
            Set(palette.Text, "ToggleSwitchContentForeground");
            Set(palette.Disabled, "ToggleSwitchHeaderForegroundDisabled");
            Set(palette.ToggleOnBg, "ToggleSwitchFillOn", "ToggleSwitchFillOnPressed", "ToggleSwitchStrokeOn", "ToggleSwitchStrokeOnPressed");
            Set(palette.ToggleOnBgHover, "ToggleSwitchFillOnPointerOver", "ToggleSwitchStrokeOnPointerOver");
            Set(palette.ToggleOnFg, "ToggleSwitchKnobFillOn", "ToggleSwitchKnobFillOnPointerOver", "ToggleSwitchKnobFillOnPressed");
            Set(palette.FieldBorderHover, "ToggleSwitchStrokeOff", "ToggleSwitchStrokeOffPointerOver", "ToggleSwitchStrokeOffPressed");
            Set(palette.Muted, "ToggleSwitchKnobFillOff", "ToggleSwitchKnobFillOffPointerOver", "ToggleSwitchKnobFillOffPressed");
            Set(palette.FieldBg, "ToggleSwitchFillOff");
            Set(palette.FieldBgHover, "ToggleSwitchFillOffPointerOver", "ToggleSwitchFillOffPressed");
        }

        void Expanders()
        {
            // Fluent's own colors are nearly white in the dark theme
            Set(palette.Text, "ExpanderHeaderForeground", "ExpanderHeaderForegroundPointerOver", "ExpanderHeaderForegroundPressed");
            Set(palette.Disabled, "ExpanderHeaderForegroundDisabled", "ExpanderChevronForegroundDisabled");
            Set(palette.ButtonBg, "ExpanderHeaderBackground");
            Set(palette.FieldBgDisabled, "ExpanderHeaderBackgroundDisabled");
            Set(palette.HoverOverlay, "ExpanderHeaderBackgroundPointerOver");
            Set(palette.PressedOverlay, "ExpanderHeaderBackgroundPressed");
            Set(palette.Line, "ExpanderHeaderBorderBrush", "ExpanderHeaderBorderBrushDisabled", "ExpanderContentBorderBrush");
            Set(palette.FieldBorderHover, "ExpanderHeaderBorderBrushPointerOver", "ExpanderHeaderBorderBrushPressed");
            Set(palette.Panel, "ExpanderContentBackground");
            Set(palette.Muted, "ExpanderChevronForeground");
            Set(palette.Text, "ExpanderChevronForegroundPointerOver", "ExpanderChevronForegroundPressed");
            Set(Brushes.Transparent, "ExpanderChevronBackground", "ExpanderChevronBackgroundDisabled", "ExpanderChevronBorderBrush", "ExpanderChevronBorderBrushDisabled");
            Set(palette.HoverOverlay, "ExpanderChevronBackgroundPointerOver");
            Set(palette.PressedOverlay, "ExpanderChevronBackgroundPressed");
            Set(Brushes.Transparent, "ExpanderChevronBorderBrushPointerOver", "ExpanderChevronBorderBrushPressed");
        }

        void MenusAndToolTips()
        {
            // menus and tooltips need opaque backgrounds
            Set(palette.PopupBg, "MenuFlyoutPresenterBackground", "ToolTipBackground");
            Set(palette.Line, "MenuFlyoutPresenterBorderBrush", "ToolTipBorderBrush");
            Set(palette.Text, "MenuFlyoutItemForeground", "MenuFlyoutItemForegroundPointerOver", "MenuFlyoutItemForegroundPressed", "ToolTipForeground");
            Set(palette.Disabled, "MenuFlyoutItemForegroundDisabled", "MenuFlyoutItemKeyboardAcceleratorTextForegroundDisabled", "MenuFlyoutSubItemChevronDisabled");
            Set(Brushes.Transparent, "MenuFlyoutItemBackground", "MenuFlyoutItemBackgroundDisabled");
            Set(palette.HoverOverlay, "MenuFlyoutItemBackgroundPointerOver");
            Set(palette.PressedOverlay, "MenuFlyoutItemBackgroundPressed");
            Set(palette.Muted, "MenuFlyoutItemKeyboardAcceleratorTextForeground", "MenuFlyoutItemKeyboardAcceleratorTextForegroundPointerOver",
                "MenuFlyoutItemKeyboardAcceleratorTextForegroundPressed", "MenuFlyoutSubItemChevron");
            Set(palette.Text, "MenuFlyoutSubItemChevronPointerOver", "MenuFlyoutSubItemChevronPressed", "MenuFlyoutSubItemChevronSubMenuOpened");
        }

        void ScrollBars()
        {
            // scrollbar thumbs, with a contrast of 3:1 in both themes (Fluent's light one has less)
            var thumb = palette.Kind == ThemeKind.Dark ? Color.FromUInt32(0xff8fa6d0) : Color.FromUInt32(0xff8593ab);
            resources["ScrollBarThumbBackgroundColor"] = thumb;
            resources["ScrollBarPanningThumbBackgroundColor"] = thumb;
            Set(new ImmutableSolidColorBrush(thumb), "ScrollBarPanningThumbBackground");
            Set(palette.Muted, "ScrollBarThumbFillPointerOver", "ScrollBarThumbFillPressed", "ScrollBarButtonArrowForeground");
            Set(palette.Text, "ScrollBarButtonArrowForegroundPointerOver", "ScrollBarButtonArrowForegroundPressed");
        }
    }
}
