// Aether Card Manager, GPL-3.0-or-later.
// How a save import went, and the ways it can stop.
namespace VibeMenuCardManager.Core.Saves;

/// <summary>The import's counts, the same as the console's (menu/launcher/pgsbak.h, om_pgs_imp).</summary>
public sealed class ImportResult
{
    public int Kai, Rings;      // files copied from each
    public int Present;         // saves our folder already has
    public int Skipped;         // folders and files left out
    public int Conflicts;       // saves our folder has in another version: never written over
    public int Older;           // the versions not taken, put into SAVES/_QUARANTINE/IMPORT
    public int Cart;            // saves over 32 KB, copied into the CART folder
    public int Alternates;      // Rings' saves from [SLOT10] to [SLOT19] when every slot was full
    public List<string> Destinations { get; } = [];

    /// <summary>The first line of IMPORT.TXT, as the console writes it.</summary>
    public string ImportTxtLine() => string.Create(System.Globalization.CultureInfo.InvariantCulture,
        $"kai={Kai} rings={Rings} present={Present} skipped={Skipped} conflicts={Conflicts} older={Older} cart_only={Cart} alternates={Alternates}\n");
}

/// <summary>The player cancelled between two files. Every file on the card is whole, and running the import again finishes
/// it.</summary>
public sealed class ImportCancelledException(ImportResult soFar) : OperationCanceledException("import cancelled")
{
    public ImportResult SoFar { get; } = soFar;
}

/// <summary>The import stopped halfway; running it again is safe.</summary>
public sealed class ImportStoppedException(string message, ImportResult soFar, Exception? inner = null)
    : Exception(message, inner)
{
    public ImportResult SoFar { get; } = soFar;
}
