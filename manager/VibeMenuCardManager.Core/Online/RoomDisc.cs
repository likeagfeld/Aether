// Aether Card Manager, GPL-3.0-or-later.
// Another room program in an online disc the player already has, without the retail image: a port of
// online/tools/roomdisc.py (mkdisc.py --room), which is the spec; a disc updated here is byte for byte the one that
// tool writes (RoomDiscTests makes its discs with the tool itself).
//
// A finished lockstep disc on our own boot chain keeps AETHER/SB.BIN = the room program, zero-filled to a multiple of
// 4, then the game's own data, which ends the file. That data may hold blocks, each with its own mark, match id and
// length: they are kept unread (roomdisc.py says how they lie). The room area runs from SB.BIN's first sector to COVER.BIN's. The
// update writes the area, SB.BIN's size in its folder record and, on a disc that has one, the stamp (DiscStamp);
// nothing else. A disc that is not such a disc, was changed outside its room program, or whose stamp is not its own
// ids, is refused with the reason and nothing written (RoomDiscException).
//
// The tool writes a new copy; the Card Manager changes the file on the card in place, so the order of the writes is
// the safety (agreed 2026-12-23): 1. the stamp is cleared and SB.BIN's size set to 0; 2. the area is written; 3. the
// real size; 4. the new stamp, last. Cut anywhere, the disc never says ids that are not its own: it has no stamp
// until all of it is in. Everything to be written is first kept in a journal file (flushed before step 1): Resume
// writes it again from the start, or removes a journal that was cut while it was written (the disc is untouched then).
// The journal goes only when every sector it holds reads back from the file as it was written (ReadsBack): until
// then the update counts as cut off and is written again.
//
// The journal also keeps the old bytes of every sector the update writes to (user decision 2026-12-24), so a disc
// whose update cannot be finished can be put back to the disc it was (PutBack): the update's writes undone last
// first, each sector set to what was there before that write. That is the same safe order: the stamp cleared and
// SB.BIN of no size, the old lobby, the old size, the old stamp last. The journal is never changed while a disc is
// part-way and says no direction: both ways write from it from their first sector, so whatever mix of old and new
// sectors a cut leaves, the update can still be finished and the disc can still be put back; the journal goes only
// when one of the two has read back whole. A journal of the first format (no old bytes) finishes the update only.
//
// Which file a journal may be written into: the journal keeps the SHA-256 of all of Track 01 that the update does NOT
// write (RestHash). Before a sector is written to finish or to put back, the file's is compared: a file of the same
// size that is another disc (made again, copied over) is refused with nothing written and the journal kept. A
// sector number outside the file is refused the same way.
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Online;

/// <summary>Refused: the message says why in one line; nothing was written.</summary>
public class RoomDiscException(string message) : Exception(message);

/// <summary>The file in the disc's place is not the disc ROOM.UPD was written for (another size, or another disc of
/// the same size): nothing is written to it, ever.</summary>
public sealed class RoomDiscNotThisDiscException(string message) : RoomDiscException(message);

/// <summary>What is kept of an update (ROOM.UPD) was read and is not what was written: a wrong byte, or a file of
/// another build. Nothing is written from it and it is never removed by itself; the player may clear it
/// (RoomUpdates.ClearUnreadable). The message is the player's line (a card build and "make online discs" show it as
/// it is); Why is for the log.</summary>
public sealed class RoomRecordException(string why) : IOException(RoomUpdateText.RecordUnreadableElsewhere)
{
    /// <summary>What does not check out, for the log: "its checksum", "its two lengths differ", ...</summary>
    public string Why { get; } = why;
}

/// <summary>The disc's file cannot be written now (ReadOnly: its Read-only box is ticked or the card refuses; else
/// another program has it open). Nothing was written, and no journal was made for it: the player frees the file and
/// saves again. A journal that was there before (an update cut off earlier) stays.</summary>
public sealed class RoomDiscBlockedException(string message, bool readOnly) : RoomDiscException(message)
{
    public bool ReadOnly { get; } = readOnly;
}

public static class RoomDisc
{
    const int Sector = Mode1Sector.Size, User = Mode1Sector.User;
    const int Head = 216;                       // mkdisc.py PAYLOAD_FMT
    const int FilesSize = 28;                   // the AOF1 block that ends the game's data
    const int CoverSize = 53248;                // COVER.BIN: 26 sectors
    const int IdAt = 168, IdSize = 24;          // "BODY", the body md5 and 4 zeros, from the data's magic
    const string DescName = "AETHER.DSC", DescMagic = "AETHER DISC 1", Front = "AETHER", Image = "SB.BIN", Cover = "COVER.BIN";
    static readonly string[] DescKeys = ["game", "id", "info", "ip", "launcher", "lib", "title", "track"];

    /// <summary>The room program and game data of a disc: the area's first sector and size in bytes, where SB.BIN's
    /// folder record is, the program (as on the disc, a multiple of 4) and the data.</summary>
    public sealed record Room(int Lba, int Area, int RecSector, int RecOff, byte[] Program, byte[] Data);

    sealed record Rec(string Name, int Lba, int Size, bool Dir, int Sector, int Offset);

    static byte[] Pad4(ReadOnlySpan<byte> b) { var o = new byte[(b.Length + 3) / 4 * 4]; b.CopyTo(o); return o; }
    static int Sectors(long bytes) => (int)((bytes + User - 1) / User);

    static ReadOnlySpan<byte> UserOf(byte[] track, int lba)
    {
        if (lba < 0 || ((long)lba + 1) * Sector > track.Length) throw new InvalidDataException("a sector lies outside Track 01");
        return track.AsSpan(lba * Sector + 16, User);
    }

    static byte[] Extent(byte[] track, int lba, int size)
    {
        var o = new byte[Sectors(size) * User];
        for (int k = 0; k * User < size; k++) UserOf(track, lba + k).CopyTo(o.AsSpan(k * User));
        return o[..size];
    }

    /// <summary>A directory's records in on-disc order (mkdisc.py records).</summary>
    static List<Rec> Records(byte[] track, int lba, int size)
    {
        if (size <= 0 || size > track.Length || ((long)lba + Sectors(size)) * Sector > track.Length)
            throw new InvalidDataException("a directory lies outside Track 01");
        var raw = Extent(track, lba, size);
        var o = new List<Rec>();
        for (int i = 0; i < raw.Length;)
        {
            int n = raw[i];
            if (n == 0) { i = (i / User + 1) * User; continue; }
            if (n < 34 || i + n > raw.Length || 33 + raw[i + 32] > n) throw new InvalidDataException("a directory record does not read");
            var e = raw.AsSpan(i, n);
            var nm = e.Slice(33, e[32]);
            string name = nm.Length == 1 && nm[0] == 0 ? "." : nm.Length == 1 && nm[0] == 1 ? ".." : Encoding.Latin1.GetString(nm).Split(';')[0];
            o.Add(new Rec(name, (int)BinaryPrimitives.ReadUInt32LittleEndian(e[2..]), (int)BinaryPrimitives.ReadUInt32LittleEndian(e[10..]),
                          (e[25] & 2) != 0, lba + i / User, i % User));
            i += n;
        }
        return o;
    }

    static Dictionary<string, Rec> Entries(byte[] track, int lba, int size)
    {
        var d = new Dictionary<string, Rec>(StringComparer.Ordinal);
        foreach (var r in Records(track, lba, size)) d[r.Name.ToUpperInvariant()] = r;
        return d;
    }

    /// <summary>Every file of the volume: path -> (lba, size) (mkdisc.py iso_extents).</summary>
    static Dictionary<string, (int Lba, int Size)> Files(byte[] track, int rootLba, int rootSize)
    {
        var files = new Dictionary<string, (int, int)>(StringComparer.Ordinal);
        void Walk(int lba, int size, string path, int depth)
        {
            if (depth > 16) return;
            foreach (var r in Records(track, lba, size))
            {
                if (r.Name is "." or "..") continue;
                string name = r.Name.ToUpperInvariant();
                if (r.Dir) Walk(r.Lba, r.Size, path + name + "/", depth + 1);
                else files[path + name] = (r.Lba, r.Size);
            }
        }
        Walk(rootLba, rootSize, "", 0);
        return files;
    }

    /// <summary>Bytes of a payload past its 216 (FDP3 the mailbox, FDP4 the save, FDP5 with its default); null when it
    /// runs past the blob or is no payload (mkdisc.py payload_extra).</summary>
    static int? PayloadExtra(ReadOnlySpan<byte> blob, int end)
    {
        var magic = blob.Slice(end - Head, 4);
        if (magic.SequenceEqual("FDP5"u8))
            return end + 24 > blob.Length ? null : 24 + (BinaryPrimitives.ReadUInt16BigEndian(blob[(end + 22)..]) + 3) / 4 * 4;
        return magic.SequenceEqual("FDP2"u8) ? 0 : magic.SequenceEqual("FDP3"u8) ? 4 : magic.SequenceEqual("FDP4"u8) ? 24 : null;
    }

    /// <summary>The offset of the game's data when exactly one payload reaches the end of blob (own: only one whose
    /// last block is AOF1 and that carries no copies; what stands in the library's place: Blocks), else -1 (roomdisc.py _payload).</summary>
    static int Payload(ReadOnlySpan<byte> blob, bool own)
    {
        int found = -1, count = 0;
        foreach (string m in new[] { "FDP2", "FDP3", "FDP4", "FDP5" })
        {
            var magic = Encoding.ASCII.GetBytes(m);
            for (int at = blob.IndexOf(magic.AsSpan()); at >= 0;)
            {
                if (at % 4 == 0 && at + Head <= blob.Length)
                {
                    int? extra = PayloadExtra(blob, at + Head);
                    uint matchId = BinaryPrimitives.ReadUInt32BigEndian(blob[(at + 8)..]);
                    uint lib = BinaryPrimitives.ReadUInt32BigEndian(blob[(at + Head - 12)..]), ip = BinaryPrimitives.ReadUInt32BigEndian(blob[(at + Head - 8)..]),
                         last = BinaryPrimitives.ReadUInt32BigEndian(blob[(at + Head - 4)..]);
                    bool ends = extra != null && at + Head + (long)extra.Value + (lib + 3L) / 4 * 4 + (ip + 3L) / 4 * 4 + (last + 3L) / 4 * 4 == blob.Length;
                    bool ours = ip == 0 && last == FilesSize && blob.Length >= FilesSize && blob.Slice(blob.Length - FilesSize, 4).SequenceEqual("AOF1"u8);
                    if (matchId != 0 && ends && (ours || !own)) { if (count++ == 0) found = at; }
                }
                int next = blob[(at + 1)..].IndexOf(magic.AsSpan());
                at = next < 0 ? -1 : at + 1 + next;
            }
        }
        return count == 1 ? found : -1;
    }

    /// <summary>AETHER.DSC's lines as a dictionary (mkdisc.py desc_parse); InvalidDataException when it is not one.</summary>
    static Dictionary<string, string> Desc(byte[] raw)
    {
        var lines = Encoding.ASCII.GetString(raw).Split('\n').Select(l => l.TrimEnd('\r')).ToList();
        if (lines.Count == 0 || lines[0] != DescMagic) throw new InvalidDataException($"{DescName} does not start \"{DescMagic}\"");
        var d = new Dictionary<string, string>(StringComparer.Ordinal);
        foreach (var ln in lines.Skip(1))
        {
            if (ln.Length == 0) continue;
            int sp = ln.IndexOf(' ');
            if (sp < 0) throw new InvalidDataException($"{DescName} has a line without a value");
            d[ln[..sp]] = ln[(sp + 1)..];
        }
        if (!d.Keys.Order(StringComparer.Ordinal).SequenceEqual(DescKeys)) throw new InvalidDataException($"{DescName} has other keys than a disc of ours");
        return d;
    }

    /// <summary>The room program and game data of a finished lockstep disc of ours (the whole Track 01 file);
    /// RoomDiscException saying why it is not one (roomdisc.py read_room).</summary>
    public static Room ReadRoom(byte[] track)
    {
        byte[] blob;
        Rec image, cover;
        Dictionary<string, Rec> root;
        Dictionary<string, string> desc;
        try
        {
            var pvd = UserOf(track, 16);
            if (!pvd[..6].SequenceEqual("\u0001CD001"u8)) throw new InvalidDataException("Track 01 is not ISO 9660 in 2352-byte sectors");
            int rootLba = (int)BinaryPrimitives.ReadUInt32LittleEndian(pvd[158..]), rootSize = (int)BinaryPrimitives.ReadUInt32LittleEndian(pvd[166..]);
            root = Entries(track, rootLba, rootSize);
            if (!root.TryGetValue(DescName, out var dsc))
                throw new RoomDiscException($"not a disc on our own boot chain (no {DescName}): make it again from the game's own disc");
            if (((long)dsc.Lba + Sectors(dsc.Size)) * Sector > track.Length) throw new InvalidDataException($"{DescName} lies outside Track 01");
            desc = Desc(Extent(track, dsc.Lba, dsc.Size));
            Rec? im = root.TryGetValue(Front, out var folder) && folder.Dir && Entries(track, folder.Lba, folder.Size).TryGetValue(Image, out var i) ? i : null;
            if (im == null || !root.TryGetValue(Cover, out var cv) || cv.Size != CoverSize) throw new InvalidDataException($"no {Front}/{Image} or no {Cover}");
            image = im;
            cover = cv;
            int area = (cover.Lba - image.Lba) * User;
            if (image.Size <= 0 || image.Size > area || ((long)cover.Lba + CoverSize / User) * Sector > track.Length)
                throw new InvalidDataException($"{Image} is not in the space before {Cover}");
            foreach (var (path, (at, size)) in Files(track, rootLba, rootSize))
                if (path != Front + "/" + Image && path != Cover && at < cover.Lba + CoverSize / User && at + Math.Max(1, Sectors(size)) > image.Lba)
                    throw new InvalidDataException($"{path} shares the room program's space");
            blob = Extent(track, image.Lba, image.Size);
        }
        catch (Exception e) when (e is InvalidDataException or ArgumentException or IndexOutOfRangeException or OverflowException)
        {
            throw new RoomDiscException("not one of our online discs: " + e.Message);
        }
        int p = Payload(blob, own: true);
        bool ipOk = desc.TryGetValue("ip", out var ipName) && root.TryGetValue(ipName.ToUpperInvariant(), out var ip) && blob.Length >= 24
                    && BinaryPrimitives.ReadUInt32BigEndian(blob.AsSpan(blob.Length - 24)) == (uint)ip.Lba
                    && BinaryPrimitives.ReadUInt32BigEndian(blob.AsSpan(blob.Length - 20)) == (uint)ip.Size
                    && blob.AsSpan(blob.Length - 16).IndexOfAnyExcept((byte)0) < 0;
        if (p < 0 || !ipOk) throw new RoomDiscException($"the disc's own game data cannot be read at the end of {Front}/{Image}");
        if (blob.AsSpan(p, 4).SequenceEqual("FDP2"u8)) throw new RoomDiscException("the disc's own game data has no mailbox: not a lockstep disc");
        Blocks(blob.AsSpan(p));
        return new Room(image.Lba, (cover.Lba - image.Lba) * User, image.Sector, image.Offset, blob[..p], blob[p..]);
    }

    /// <summary>How many blocks the game's data has; RoomDiscException when their lengths do not add up or one is for
    /// another match id (roomdisc.py blocks).</summary>
    static int Blocks(ReadOnlySpan<byte> data)
    {
        const string newer = "this disc was made by a newer version: update the Aether Card Manager, then update the disc";
        uint size = BinaryPrimitives.ReadUInt32BigEndian(data[(Head - 12)..]);
        if (size % 4 != 0) throw new RoomDiscException(newer);
        int count = 0;
        for (var left = data[..^FilesSize][^(int)size..]; left.Length > 0; count++)
        {
            uint n = left.Length < 16 ? 0 : BinaryPrimitives.ReadUInt32BigEndian(left[8..]);
            if (n < 16 || n % 4 != 0 || n > (uint)left.Length) throw new RoomDiscException(newer);
            if (!left.Slice(4, 4).SequenceEqual(data.Slice(8, 4)))
                throw new RoomDiscException("a part of the disc's own game data is another game's: make it again from the game's own disc");
            left = left[(int)n..];
        }
        return count;
    }

    /// <summary>RoomDiscException unless `program` looks like a bare room program (roomdisc.py check_program).</summary>
    public static void CheckProgram(byte[] program)
    {
        if (Payload(program, own: false) >= 0)
            throw new RoomDiscException("not a bare room program: a disc's game data follows it");
        if (program.Length < 0x30 || BinaryPrimitives.ReadUInt32BigEndian(program.AsSpan(0x2C)) != 0x06080000
            || program.AsSpan().IndexOf("FDP5"u8) < 0 || program.AsSpan().IndexOf("AOF1"u8) < 0)
            throw new RoomDiscException("not a room program");
    }

    /// <summary>Which room program this is: zlib's CRC-32 of it, zero-filled to a multiple of 4.</summary>
    public static uint ProgramId(ReadOnlySpan<byte> program) => CommonHeader.Crc32(Pad4(program));

    static byte[] SizeField(ReadOnlySpan<byte> user, int off, int size)
    {
        var s = user.ToArray();
        BinaryPrimitives.WriteUInt32LittleEndian(s.AsSpan(off + 10), (uint)size);
        BinaryPrimitives.WriteUInt32BigEndian(s.AsSpan(off + 14), (uint)size);
        return s;
    }

    static byte[] WithStamp(ReadOnlySpan<byte> user, ReadOnlySpan<byte> field)
    {
        var s = user.ToArray();
        field.CopyTo(s.AsSpan(DiscStamp.At));
        return s;
    }

    /// <summary>MD5, lower-case hex, of the disc but for its room program (roomdisc.py body_md5): Track 01 with the
    /// room area and the cover slot as zeros, SB.BIN's size as zero and the stamp's 64 bytes as zeros, each such
    /// sector built anew.</summary>
    public static string BodyMd5(byte[] track, Room room)
    {
        var masked = new SortedDictionary<int, byte[]>();
        for (int k = 0; k < (room.Area + CoverSize) / User; k++) masked[room.Lba + k] = Mode1Sector.Build(room.Lba + k, new byte[User]);
        masked[room.RecSector] = Mode1Sector.Build(room.RecSector, SizeField(UserOf(track, room.RecSector), room.RecOff, 0));
        masked[DiscStamp.Lba] = Mode1Sector.Build(DiscStamp.Lba, WithStamp(UserOf(track, DiscStamp.Lba), new byte[DiscStamp.Size]));
        using var h = IncrementalHash.CreateHash(HashAlgorithmName.MD5);
        int at = 0;
        foreach (var (lba, sec) in masked)
        {
            h.AppendData(track.AsSpan(at * Sector, (lba - at) * Sector));
            h.AppendData(sec);
            at = lba + 1;
        }
        h.AppendData(track.AsSpan(at * Sector));
        return Convert.ToHexStringLower(h.GetHashAndReset());
    }

    /// <summary>The body md5 a disc's game data says it was built with, or null.</summary>
    public static string? BuildId(byte[] data) =>
        data.Length >= IdAt + IdSize && data.AsSpan(IdAt, 4).SequenceEqual("BODY"u8) ? Convert.ToHexStringLower(data.AsSpan(IdAt + 4, 16)) : null;

    /// <summary>The stamp of a disc with this room and body md5 (roomdisc.py make_stamp): both sent CRCs with 0 as 1.</summary>
    public static byte[] MakeStamp(Room room, string body)
    {
        uint data = CommonHeader.Crc32(room.Data), whole = CommonHeader.Crc32([.. room.Program, .. room.Data]);
        return DiscStamp.Make(new DiscIds(BinaryPrimitives.ReadUInt32BigEndian(room.Data.AsSpan(8)), data == 0 ? 1 : data, whole == 0 ? 1 : whole,
                                          ProgramId(room.Program), body));
    }

    /// <summary>The second checksum the disc would send with `program` as its room program (0 sent as 1), or null
    /// when the disc already has it. RoomDiscException when the disc is not one of ours.</summary>
    public static uint? WholeCrcWith(byte[] track, byte[] program)
    {
        var room = ReadRoom(track);
        byte[] prog = Pad4(program);
        if (prog.AsSpan().SequenceEqual(room.Program)) return null;
        uint whole = CommonHeader.Crc32([.. prog, .. room.Data]);
        return whole == 0 ? 1 : whole;
    }

    static byte[]? StampOf(byte[] track)
    {
        var f = UserOf(track, DiscStamp.Lba).Slice(DiscStamp.At, DiscStamp.Size);
        return f.IndexOfAnyExcept((byte)0) < 0 ? null : f.ToArray();
    }

    /// <summary>The disc's room and body md5; RoomDiscException when its build id or its stamp is not the disc's own
    /// (roomdisc.py check_disc).</summary>
    public static (Room Room, string Body) CheckDisc(byte[] track)
    {
        var room = ReadRoom(track);
        string body = BodyMd5(track, room);
        if (BuildId(room.Data) is string want && want != body)
            throw new RoomDiscException($"this disc was changed outside its room program since it was built (body md5 {body}, built as {want}): make it again from the game's own disc");
        if (StampOf(track) is { } field && !field.AsSpan().SequenceEqual(MakeStamp(room, body)))
            throw new RoomDiscException("the ids in sector 16 are not this disc's: it was changed by hand, or an update was cut off; make it again from the game's own disc");
        return (room, body);
    }

    // ---- the update in place ----

    /// <summary>One sector to write: the step it belongs to (1 clear, 2 the area, 3 the size, 4 the stamp), its lba and
    /// its 2352 bytes.</summary>
    public sealed record Write(int Step, int Lba, byte[] Sector);

    /// <summary>Every sector an update of `track` to `program` writes, in order; null when the disc already has this
    /// program. RoomDiscException, with nothing to write, when it cannot be (roomdisc.py check_disc and put_program).</summary>
    public static List<Write>? Plan(byte[] track, byte[] program) => Plan(track, program, null);

    /// <summary>Plan, for a disc that must be the one a list names: `wantBody` (lower-case hex, or null for no such
    /// list) is the body md5 the list has for it, compared with the one computed here from the whole of Track 01,
    /// never with what the disc's stamp says.</summary>
    public static List<Write>? Plan(byte[] track, byte[] program, string? wantBody)
    {
        CheckProgram(program);
        var (room, body) = CheckDisc(track);
        if (wantBody != null && body != wantBody)
            throw new RoomDiscException($"this disc is not the one the games list names (body md5 {body}, listed as {wantBody}): make it again from the game's own disc");
        byte[] prog = Pad4(program);
        if (prog.AsSpan().SequenceEqual(room.Program)) return null;
        if (Blocks(room.Data) > 0 && program.AsSpan().IndexOf("ADBLKRD1"u8) < 0)            // roomdisc.py READER: it would find no game data
            throw new RoomDiscException("this disc needs a newer room program: this one does not read all of its game data");
        byte[] blob = [.. prog, .. room.Data];
        if (blob.Length > room.Area)
            throw new RoomDiscException($"the room program is too big for this disc: {blob.Length} bytes with the game's data, room for {room.Area}");
        bool stamped = StampOf(track) != null;
        var touched = new List<int> { room.RecSector };
        if (stamped) touched.Add(DiscStamp.Lba);
        touched.AddRange(Enumerable.Range(room.Lba, room.Area / User));
        foreach (int lba in touched)
            if (!Mode1Sector.Build(lba, UserOf(track, lba).ToArray()).AsSpan().SequenceEqual(track.AsSpan(lba * Sector, Sector)))
                throw new RoomDiscException($"sector {lba} is damaged (its EDC/ECC does not match its data); nothing changed");
        int size = blob.Length;
        Array.Resize(ref blob, room.Area);
        var w = new List<Write>();
        // 1. no stamp, and SB.BIN of no size: from here on the disc says nothing of itself
        if (stamped) w.Add(new Write(1, DiscStamp.Lba, Mode1Sector.Build(DiscStamp.Lba, WithStamp(UserOf(track, DiscStamp.Lba), new byte[DiscStamp.Size]))));
        w.Add(new Write(1, room.RecSector, Mode1Sector.Build(room.RecSector, SizeField(UserOf(track, room.RecSector), room.RecOff, 0))));
        // 2. the program and the game's data behind it, the rest of the area zeros
        for (int k = 0; k < room.Area / User; k++) w.Add(new Write(2, room.Lba + k, Mode1Sector.Build(room.Lba + k, blob[(k * User)..((k + 1) * User)])));
        // 3. the real size
        w.Add(new Write(3, room.RecSector, Mode1Sector.Build(room.RecSector, SizeField(UserOf(track, room.RecSector), room.RecOff, size))));
        // 4. the new stamp, last: the body md5 is the disc's as it was built
        if (stamped)
        {
            var now = new Room(room.Lba, room.Area, room.RecSector, room.RecOff, prog, room.Data);
            w.Add(new Write(4, DiscStamp.Lba, Mode1Sector.Build(DiscStamp.Lba, WithStamp(UserOf(track, DiscStamp.Lba), MakeStamp(now, body)))));
        }
        return w;
    }

    // the first format (sectors to write only) and today's (its own length, the old sectors, the hash); both are the
    // magic's length. "UPDATE 2" was a build of this branch that was never given out: its file is not read (ReadJournal)
    static readonly byte[] JournalMagic1 = "AETHER ROOM UPDATE 1\n"u8.ToArray(), JournalMagic = "AETHER ROOM UPDATE 3\n"u8.ToArray();

    /// <summary>The journal's bytes: the magic, the whole file's length twice (int64 each), the disc's name for
    /// whoever keeps the journal (UTF-8, its length first), the track file's length, the number of sectors, each as step, lba and its 2352 bytes; then how many
    /// sectors the update writes to and each as lba and the 2352 bytes it had before the update (`old`, in the order
    /// they are first written); then `rest`, the 32 bytes of RestHash; then zlib's CRC-32 of all before it.</summary>
    static byte[] Journal(string disc, long trackLength, List<Write> writes, List<(int Lba, byte[] Sector)> old, byte[] rest)
    {
        using var m = new MemoryStream();
        m.Write(JournalMagic);
        byte[] name = Encoding.UTF8.GetBytes(disc);
        Span<byte> n = stackalloc byte[12];
        // the whole file's length, twice (ReadJournal: what tells "cut short" from a wrong byte)
        long total = JournalMagic.Length + 16 + 4 + name.Length + 12 + (long)writes.Count * (5 + Sector) + 4 + (long)old.Count * (4 + Sector) + rest.Length + 4;
        BinaryPrimitives.WriteInt64BigEndian(n, total);
        m.Write(n[..8]);
        m.Write(n[..8]);
        BinaryPrimitives.WriteInt32BigEndian(n, name.Length);
        m.Write(n[..4]);
        m.Write(name);
        BinaryPrimitives.WriteInt64BigEndian(n, trackLength);
        BinaryPrimitives.WriteInt32BigEndian(n[8..], writes.Count);
        m.Write(n);
        Span<byte> h = stackalloc byte[5];
        foreach (var w in writes)
        {
            h[0] = (byte)w.Step;
            BinaryPrimitives.WriteInt32BigEndian(h[1..], w.Lba);
            m.Write(h);
            m.Write(w.Sector);
        }
        BinaryPrimitives.WriteInt32BigEndian(n, old.Count);
        m.Write(n[..4]);
        foreach (var (lba, sector) in old)
        {
            BinaryPrimitives.WriteInt32BigEndian(n, lba);
            m.Write(n[..4]);
            m.Write(sector);
        }
        m.Write(rest);
        Span<byte> c = stackalloc byte[4];
        BinaryPrimitives.WriteUInt32BigEndian(c, CommonHeader.Crc32(m.GetBuffer().AsSpan(0, (int)m.Length)));
        m.Write(c);
        return m.ToArray();
    }

    /// <summary>The old disc's sector at each place `writes` write to, in the order they are first written.</summary>
    static List<(int Lba, byte[] Sector)> OldSectors(byte[] track, List<Write> writes)
    {
        var o = new List<(int, byte[])>();
        var seen = new HashSet<int>();
        foreach (var w in writes)
            if (seen.Add(w.Lba)) o.Add((w.Lba, track.AsSpan(w.Lba * Sector, Sector).ToArray()));
        return o;
    }

    const int RestSize = 32;

    /// <summary>SHA-256 of a track file but for the sectors at `lbas`: every other sector in order, then whatever
    /// follows the last whole sector. What a journal keeps of the disc it was made for, over the part of it the update
    /// never writes.</summary>
    static byte[] RestHash(Stream f, IEnumerable<int> lbas)
    {
        var skip = new HashSet<int>(lbas);
        using var h = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        var sector = new byte[Sector];
        f.Position = 0;
        for (int lba = 0; ; lba++)
        {
            int n = f.ReadAtLeast(sector, Sector, throwOnEndOfStream: false);
            if (n == 0) break;
            if (n < Sector || !skip.Contains(lba)) h.AppendData(sector, 0, n);
            if (n < Sector) break;
        }
        return h.GetHashAndReset();
    }

    /// <summary>RoomDiscException, with nothing written, unless the file at `track01` is the disc the journal was made
    /// for: its size, and every sector number inside it (RoomRecordException: no update of ours writes outside); RoomDiscBlockedException when it cannot be written now; then
    /// (a journal that keeps it) its RestHash.</summary>
    static void CheckIsDisc(string track01, string journal, long trackLength, List<Write> writes, byte[]? rest)
    {
        string name = Path.GetFileName(journal);
        if (new FileInfo(track01).Length != trackLength)
            throw new RoomDiscNotThisDiscException($"{name} is not this disc's (another size): nothing written");
        if (writes.Any(w => w.Lba < 0 || ((long)w.Lba + 1) * Sector > trackLength))
            throw new RoomRecordException("it names a sector outside the track");
        if (WriteBlock(track01) is string why) throw Blocked(track01, why);        // the journal stays: finished once the file is free
        if (rest == null) return;
        using var f = new FileStream(track01, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        if (!RestHash(f, writes.Select(w => w.Lba)).AsSpan().SequenceEqual(rest))
            throw new RoomDiscNotThisDiscException($"{name} is not this disc's (the file is another disc, or was changed since the update began): nothing written");
    }

    static RoomRecordException Damaged(string why) => new(why);

    /// <summary>A whole journal's sectors and the track length it was made for. Null only for a file that is shorter
    /// than it says it is: cut while it was written, before any sector of the disc was, so it may be removed. A file
    /// that is as long as it says (or longer) and does not check out, or whose first line is not one this build
    /// reads, is a RoomRecordException (an IOException): it may be a whole journal that reads wrong right now, of a
    /// disc that is part-way, and is never removed for it.
    /// "As long as it says": today's format says its own total length right after its first line, twice; two numbers
    /// that differ are a wrong byte (RoomRecordException), so no wrong byte in a length makes a whole file read as cut
    /// short. The first format has no such number and is measured by its own counts.
    /// Old: the sectors' bytes before the update, by lba; null in a journal of the first format, or when they are not
    /// one for each place written to (such a journal finishes the update and cannot put the disc back). Hash: the
    /// RestHash it keeps; null in a journal of the first format.</summary>
    static (string Disc, long TrackLength, List<Write> Writes, Dictionary<int, byte[]>? Old, byte[]? Hash)? ReadJournal(byte[] j)
    {
        int at = JournalMagic.Length;
        if (j.Length < at) return null;                                     // not even its first line
        bool first = j.AsSpan(0, at).SequenceEqual(JournalMagic1);
        if (!first && !j.AsSpan(0, at).SequenceEqual(JournalMagic)) throw Damaged("its first line is not one this Card Manager reads");
        if (!first)
        {
            if (j.Length < at + 16) return null;
            long total = BinaryPrimitives.ReadInt64BigEndian(j.AsSpan(at));
            if (total != BinaryPrimitives.ReadInt64BigEndian(j.AsSpan(at + 8))) throw Damaged("its two lengths differ");
            if (total < at + 16) throw Damaged("its length");
            if (j.Length < total) return null;                              // shorter than it says: cut while it was written
            if (j.Length > total) throw Damaged("it is longer than it says");
            at += 16;
            // from here the file is as long as it says: whatever does not add up is a wrong byte, never "cut short"
            if (BinaryPrimitives.ReadUInt32BigEndian(j.AsSpan(j.Length - 4)) != CommonHeader.Crc32(j.AsSpan(0, j.Length - 4))) throw Damaged("its checksum");
        }
        // the first format: shorter than its counts say is cut short; today's is already as long as it says
        (string, long, List<Write>, Dictionary<int, byte[]>?, byte[]?)? Shorter()
        {
            if (first) return null;
            throw Damaged("its counts");
        }
        if (j.Length < at + 4) return Shorter();
        int nameLength = BinaryPrimitives.ReadInt32BigEndian(j.AsSpan(at));
        at += 4;
        if (nameLength < 0) throw Damaged("its name");
        if (j.Length < at + (long)nameLength + 12) return Shorter();
        string disc = Encoding.UTF8.GetString(j.AsSpan(at, nameLength));
        at += nameLength;
        long length = BinaryPrimitives.ReadInt64BigEndian(j.AsSpan(at));
        int count = BinaryPrimitives.ReadInt32BigEndian(j.AsSpan(at + 8));
        at += 12;
        if (count < 0) throw Damaged("its number of sectors");
        long sectorsEnd = at + (long)count * (5 + Sector), end = sectorsEnd + 4;
        int olds = 0;
        if (!first)
        {
            if (j.Length < sectorsEnd + 4) return Shorter();
            olds = BinaryPrimitives.ReadInt32BigEndian(j.AsSpan((int)sectorsEnd));
            if (olds < 0) throw Damaged("its number of old sectors");
            end = sectorsEnd + 4 + (long)olds * (4 + Sector) + RestSize + 4;
        }
        if (j.Length < end) return Shorter();
        if (j.Length > end) throw Damaged("it is longer than it says");
        if (first && BinaryPrimitives.ReadUInt32BigEndian(j.AsSpan(j.Length - 4)) != CommonHeader.Crc32(j.AsSpan(0, j.Length - 4))) throw Damaged("its checksum");
        var w = new List<Write>(count);
        for (int i = 0; i < count; i++, at += 5 + Sector)
            w.Add(new Write(j[at], BinaryPrimitives.ReadInt32BigEndian(j.AsSpan(at + 1)), j.AsSpan(at + 5, Sector).ToArray()));
        if (first) return (disc, length, w, null, null);
        at += 4;
        var old = new Dictionary<int, byte[]>(olds);
        for (int i = 0; i < olds; i++, at += 4 + Sector)
            old[BinaryPrimitives.ReadInt32BigEndian(j.AsSpan(at))] = j.AsSpan(at + 4, Sector).ToArray();
        return (disc, length, w, w.All(x => old.ContainsKey(x.Lba)) ? old : null, j.AsSpan(at, RestSize).ToArray());
    }

    /// <summary>The update's writes undone, last first: each sector set to what was there before that write (what an
    /// earlier write of the update left there, else the old disc's sector), in the step of the write it undoes. For a
    /// stamped disc that is: the stamp cleared, SB.BIN of no size, the old lobby from its last sector to its first,
    /// the old size, the old stamp last.</summary>
    static List<Write> Undo(List<Write> writes, Dictionary<int, byte[]> old)
    {
        var o = new List<Write>(writes.Count);
        for (int i = writes.Count - 1; i >= 0; i--)
        {
            int earlier = i - 1;
            while (earlier >= 0 && writes[earlier].Lba != writes[i].Lba) earlier--;
            o.Add(new Write(writes[i].Step, writes[i].Lba, earlier >= 0 ? writes[earlier].Sector : old[writes[i].Lba]));
        }
        return o;
    }

    /// <summary>The sectors written to the track file in order, each step flushed to the disk before the next, then
    /// read back: IOException, with the journal still there, when a sector is not on the disc as it was written.
    /// `wrote`: called after each sector with how many are in, and with 0 once all are flushed and before they are
    /// read back (tests end the update, or spoil a sector, there).</summary>
    internal static void Apply(string track01, List<Write> writes, Action<int>? wrote)
    {
        using (var f = new FileStream(track01, FileMode.Open, FileAccess.ReadWrite, FileShare.Read))
        {
            int n = 0, step = writes.Count > 0 ? writes[0].Step : 0;
            foreach (var w in writes)
            {
                if (w.Step != step) { f.Flush(flushToDisk: true); step = w.Step; }
                f.Position = (long)w.Lba * Sector;
                f.Write(w.Sector);
                wrote?.Invoke(++n);
            }
            f.Flush(flushToDisk: true);
        }
        wrote?.Invoke(0);
        if (ReadsBack(track01, writes) is int bad)
            throw new IOException($"sector {bad} of {Path.GetFileName(track01)} did not read back as it was written: the update is not finished");
    }

    /// <summary>The first sector (its lba) that is not in the file as the last of `writes` for it left it; null when
    /// all of them are. What it proves: the file, opened again after the flush, gives the sectors back. The system
    /// may answer that from its own cache, so it is not proof that the card itself holds them (a read past the
    /// cache needs unbuffered, sector-aligned reads, which are not done here).</summary>
    public static int? ReadsBack(string track01, List<Write> writes)
    {
        var last = new SortedDictionary<int, byte[]>();
        foreach (var w in writes) last[w.Lba] = w.Sector;
        using var f = new FileStream(track01, FileMode.Open, FileAccess.Read, FileShare.Read);
        var have = new byte[Sector];
        foreach (var (lba, want) in last)
        {
            f.Position = (long)lba * Sector;
            if (f.ReadAtLeast(have, Sector, throwOnEndOfStream: false) != Sector || !have.AsSpan().SequenceEqual(want)) return lba;
        }
        return null;
    }

    /// <summary>Why the track file cannot be written now: "read-only" (its Read-only box, or the card refuses),
    /// "open" (another program has it), or null when it can. Opens it for writing and closes it; writes nothing and
    /// never changes the file's Read-only box (that is the player's).</summary>
    public static string? WriteBlock(string track01)
    {
        try
        {
            if ((File.GetAttributes(track01) & FileAttributes.ReadOnly) != 0) return "read-only";
            using (new FileStream(track01, FileMode.Open, FileAccess.ReadWrite, FileShare.Read)) { }
            return null;
        }
        catch (UnauthorizedAccessException) { return "read-only"; }
        catch (IOException e) when (e is not (FileNotFoundException or DirectoryNotFoundException)) { return "open"; }
    }

    static RoomDiscBlockedException Blocked(string track01, string why) =>
        new($"{Path.GetFileName(track01)} is {(why == "open" ? "open in another program" : "read-only")}: nothing written", why != "open");

    /// <summary>`program` in place of the room program of the disc at `track01`, in place and in the safe order (see
    /// the top). False: the disc already has it, nothing written. RoomDiscException: refused, nothing written. An
    /// update that was cut off is taken up first (Resume). `journal`: the file that keeps what is to be written
    /// while it is; `disc`: the disc's name kept in it (Pending gives it back); `wantBody`: as Plan's. `wrote` is
    /// also called with -1 once the journal is on the card, before the first sector is written.
    /// RoomDiscBlockedException when the file cannot be written now (read-only, or open elsewhere): nothing written
    /// and no journal made. IOException
    /// when the sectors do not read back as written: the journal stays, and the update is one that was cut off.</summary>
    public static bool Update(string track01, byte[] program, string journal, Action<int>? wrote = null, string disc = "", string? wantBody = null)
    {
        if (Pending(journal) is string waits && waits != disc)
            throw new RoomDiscException($"the update of {(waits.Length > 0 ? waits : "another disc")} that was cut off has to be finished first: nothing written");
        Resume(track01, journal);
        byte[] track = File.ReadAllBytes(track01);
        if (Plan(track, program, wantBody) is not { } writes) return false;
        // before there is a journal: a file that cannot be written is refused with nothing left behind (a journal
        // for it would be found, and fail, at every later save)
        if (WriteBlock(track01) is string why) throw Blocked(track01, why);
        using (var j = new FileStream(journal, FileMode.Create, FileAccess.Write, FileShare.None))
        {
            j.Write(Journal(disc, track.Length, writes, OldSectors(track, writes), RestHash(new MemoryStream(track, writable: false), writes.Select(w => w.Lba))));
            j.Flush(flushToDisk: true);
        }
        wrote?.Invoke(-1);          // from here the disc counts as being written: what is to be written is on the card
        Apply(track01, writes, wrote);
        File.Delete(journal);
        return true;
    }

    /// <summary>The disc's name a whole journal was written with (an update of it was cut off and waits for Resume);
    /// null with no journal, one that was cut while it was written, or one that does not read right now.</summary>
    public static string? Pending(string journal)
    {
        try { return File.Exists(journal) && ReadJournal(ReadFile(journal)) is { } j ? j.Disc : null; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>As Pending, for whoever may then remove the journal: null only with no journal or one cut while it was
    /// written (shorter than it says). A journal the card does not give back right now, or one of full length that
    /// does not check out, is an IOException here, never "not one" (removed for that, the disc it belongs to could
    /// not be finished any more).</summary>
    internal static string? PendingOrThrow(string journal) => File.Exists(journal) && ReadJournal(ReadFile(journal)) is { } j ? j.Disc : null;

    /// <summary>Finishes an update that was cut off: a whole journal is written to the disc again from its first
    /// sector and removed (true); one cut while it was written (shorter than it says) is removed, the disc being as
    /// it was (false). False with no journal. IOException, the journal kept, for one of full length that does not
    /// read as it was written. RoomDiscException when the journal is for another file (the track's length differs, or what
    /// the update does not write of it: CheckIsDisc), and RoomDiscBlockedException when the file cannot be written
    /// now: nothing written, the journal kept.</summary>
    public static bool Resume(string track01, string journal) => Resume(track01, journal, null);

    /// <summary>Tests: a journal file's bytes (a card that does not give the file back throws here).</summary>
    internal static readonly AsyncLocal<Func<string, byte[]>?> ReadJournalForTests = new();
    static byte[] ReadFile(string journal) => ReadJournalForTests.Value is { } read ? read(journal) : File.ReadAllBytes(journal);

    /// <summary>`wrote`: as Update's (tests end the writing part-way there).</summary>
    internal static bool Resume(string track01, string journal, Action<int>? wrote)
    {
        if (!File.Exists(journal)) return false;
        if (ReadJournal(ReadFile(journal)) is not { } j) { File.Delete(journal); return false; }
        CheckIsDisc(track01, journal, j.TrackLength, j.Writes, j.Hash);
        Apply(track01, j.Writes, wrote);
        File.Delete(journal);
        return true;
    }

    /// <summary>The other direction: the disc put back to the one it was before the update the journal is of, the
    /// update's writes undone last first (Undo) and read back, then the journal removed (true). False with no
    /// journal, and for one cut while it was written, which is removed (the disc is as it was). Nothing written and
    /// the journal kept: RoomDiscException for a journal of the first format (it has no old bytes) or of another file,
    /// RoomDiscBlockedException when the file cannot be written now. IOException when the card stops, or the sectors
    /// do not read back: the journal stays as it is, and the update can still be finished (Resume) or the disc put
    /// back from it. `wrote`: as Update's.</summary>
    public static bool PutBack(string track01, string journal, Action<int>? wrote = null)
    {
        if (!File.Exists(journal)) return false;
        if (ReadJournal(ReadFile(journal)) is not { } j) { File.Delete(journal); return false; }
        if (j.Old is not { } old)
            throw new RoomDiscException($"{Path.GetFileName(journal)} was written by an earlier Card Manager and keeps no old sectors: the disc cannot be put back, only finished; nothing written");
        CheckIsDisc(track01, journal, j.TrackLength, j.Writes, j.Hash);
        Apply(track01, Undo(j.Writes, old), wrote);
        File.Delete(journal);
        return true;
    }

    /// <summary>The sectors PutBack writes for a journal, in order; null when it cannot be put back from it (none,
    /// not a whole one, or one of the first format). Reads only.</summary>
    internal static List<Write>? PutBackWrites(string journal)
    {
        try
        {
            if (!File.Exists(journal) || ReadJournal(ReadFile(journal)) is not { } j || j.Old is not { } old) return null;
            return Undo(j.Writes, old);
        }
        catch (IOException) { return null; }
    }
}
