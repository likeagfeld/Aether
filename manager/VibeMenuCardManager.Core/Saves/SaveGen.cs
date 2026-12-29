// Aether Card Manager, GPL-3.0-or-later.
// Finds a save slot's current set, by the same rule as menu/src/savegen.c (BSD-3-Clause).
namespace VibeMenuCardManager.Core.Saves;

public static class SaveGen
{
    public const string Done = "DONE.TXT";

    static string D(uint v, int digits) => v.ToString(new string('0', digits), System.Globalization.CultureInfo.InvariantCulture);

    /// <summary>The folder of a hundred sets, "/G" and three digits.</summary>
    public static string Shard(string d, uint g) => d + "/G" + D(g / 100, 3);

    /// <summary>The folder of one set, "/Gnnn/Gnnnnn".</summary>
    public static string Dir(string d, uint g) => Shard(d, g) + "/G" + D(g, 5);

    /// <summary>The number in "G" and exactly `digits` digits, else -1.</summary>
    public static int Num(string name, int digits)
    {
        if (name.Length == 0 || (name[0] != 'G' && name[0] != 'g')) return -1;
        int v = 0;
        for (int k = 1; k <= digits; k++)
        {
            if (k >= name.Length || name[k] < '0' || name[k] > '9') return -1;
            v = v * 10 + (name[k] - '0');
        }
        return name.Length == digits + 1 ? v : -1;
    }

    /// <summary>The highest number below `lim` among d's folders, -1 for none; with `bits` it marks the sets of the hundred
    /// `sh`.</summary>
    static int Scan(CardFs fs, string d, int digits, int lim, uint sh, bool[]? bits)
    {
        int max = -1;
        foreach (var e in fs.List(d))
        {
            int v;
            if (!e.IsDir || (v = Num(e.Name, digits)) < 0) continue;
            if (digits == 5)
            {
                if ((uint)v / 100 != sh || v == 0) continue;
                bits![v % 100] = true;
            }
            if (v < lim && v > max) max = v;
        }
        return max;
    }

    /// <summary>The current set, the highest numbered one that has DONE.TXT; number 0 is the folder itself.</summary>
    public static (string Path, uint Gen) Cur(CardFs fs, string d)
    {
        int lim = 1000;
        for (; ; )
        {
            int sh = Scan(fs, d, 3, lim, 0, null);
            if (sh < 0) break;
            var bits = new bool[100];
            Scan(fs, Shard(d, (uint)sh * 100), 5, 100000, (uint)sh, bits);
            for (int k = 99; k >= 0; k--)
            {
                if (!bits[k]) continue;
                uint n = (uint)sh * 100 + (uint)k;
                string g = Dir(d, n);
                if (!fs.Absent(g + "/" + Done)) return (g, n);
            }
            lim = sh;                                     // none finished here: try the hundred below
        }
        return (d, 0);
    }
}
