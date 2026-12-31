// Aether Card Manager, GPL-3.0-or-later.
// Calling Windows' own functions without a library: a method by its place, an answer that comes later, and the small object
// Windows calls back.
using System.Runtime.InteropServices;

namespace VibeMenuCardManager.Core.Adapter;

/// <summary>One Windows object. Disposing it gives it back.</summary>
sealed unsafe class WinObject(nint p) : IDisposable
{
    nint _p = p;
    public bool Is => _p != 0;
    public nint P => _p != 0 ? _p : throw new ObjectDisposedException(nameof(WinObject));

    public void Dispose()
    {
        var p = Interlocked.Exchange(ref _p, 0);
        if (p != 0) Marshal.Release(p);
        GC.SuppressFinalize(this);
    }
    ~WinObject() => Dispose();

    void* At(int place) => (*(void***)P)[place];
    static void Check(int hr) { if (hr < 0) throw new LinkLostException("Windows said " + hr.ToString("x8")); }

    public WinObject As(in Guid id) { Check(Marshal.QueryInterface(P, in id, out var q)); return new(q); }

    public void Call(int place) => Check(((delegate* unmanaged[Stdcall]<nint, int>)At(place))(P));
    public void Call(int place, int a) => Check(((delegate* unmanaged[Stdcall]<nint, int, int>)At(place))(P, a));
    public void CallByte(int place, byte a) => Check(((delegate* unmanaged[Stdcall]<nint, byte, int>)At(place))(P, a));
    public int Int(int place) { int v = 0; Check(((delegate* unmanaged[Stdcall]<nint, int*, int>)At(place))(P, &v)); return v; }
    public short Short(int place) { short v = 0; Check(((delegate* unmanaged[Stdcall]<nint, short*, int>)At(place))(P, &v)); return v; }
    public byte Byte(int place) { byte v = 0; Check(((delegate* unmanaged[Stdcall]<nint, byte*, int>)At(place))(P, &v)); return v; }
    public ulong ULong(int place) { ulong v = 0; Check(((delegate* unmanaged[Stdcall]<nint, ulong*, int>)At(place))(P, &v)); return v; }
    public Guid Guid(int place) { Guid v = default; Check(((delegate* unmanaged[Stdcall]<nint, Guid*, int>)At(place))(P, &v)); return v; }
    public string Text(int place)
    {
        nint s = 0;
        Check(((delegate* unmanaged[Stdcall]<nint, nint*, int>)At(place))(P, &s));
        try { uint n = 0; var c = WinRt.WindowsGetStringRawBuffer(s, &n); return new string(c, 0, (int)n); }
        finally { WinRt.WindowsDeleteString(s); }
    }
    public WinObject Obj(int place) { nint v = 0; Check(((delegate* unmanaged[Stdcall]<nint, nint*, int>)At(place))(P, &v)); return new(v); }
    public WinObject Obj(int place, int a) { nint v = 0; Check(((delegate* unmanaged[Stdcall]<nint, int, nint*, int>)At(place))(P, a, &v)); return new(v); }
    public WinObject Obj(int place, ulong a) { nint v = 0; Check(((delegate* unmanaged[Stdcall]<nint, ulong, nint*, int>)At(place))(P, a, &v)); return new(v); }
    public WinObject Obj(int place, Guid a, int b) { nint v = 0; Check(((delegate* unmanaged[Stdcall]<nint, Guid, int, nint*, int>)At(place))(P, a, b, &v)); return new(v); }
    public WinObject Obj(int place, WinObject a, int b) { nint v = 0; Check(((delegate* unmanaged[Stdcall]<nint, nint, int, nint*, int>)At(place))(P, a.P, b, &v)); return new(v); }
    public WinObject FromBytes(int place, ReadOnlySpan<byte> b)
    {
        nint v = 0;
        fixed (byte* q = b) Check(((delegate* unmanaged[Stdcall]<nint, uint, byte*, nint*, int>)At(place))(P, (uint)b.Length, q, &v));
        return new(v);
    }
    public byte[] ToBytes(int place, WinObject buffer)
    {
        uint n = 0;
        byte* q = null;
        Check(((delegate* unmanaged[Stdcall]<nint, nint, uint*, byte**, int>)At(place))(P, buffer.P, &n, &q));
        try { return new ReadOnlySpan<byte>(q, (int)n).ToArray(); }
        finally { Marshal.FreeCoTaskMem((nint)q); }
    }
    /// <summary>Registers a handler; the number returned is only needed to take it away again.</summary>
    public long Add(int place, WinHandler h) { long v = 0; Check(((delegate* unmanaged[Stdcall]<nint, nint, long*, int>)At(place))(P, h.P, &v)); return v; }

    internal void SetDone(WinHandler h) => Check(((delegate* unmanaged[Stdcall]<nint, nint, int>)At(WinBluetoothTable.IAsyncOperation_put_Completed))(P, h.P));
}

static class WinLater
{
    /// <summary>The answer of a call that takes a while. Cancelled: Windows is told to stop, and the answer is given back.</summary>
    public static async Task<WinObject> Later(this WinObject o, Guid handler, CancellationToken ct)
    {
        var done = new TaskCompletionSource<int>(TaskCreationOptions.RunContinuationsAsynchronously);
        using var h = new WinHandler(handler, (_, status) => done.TrySetResult((int)status));
        o.SetDone(h);
        using var info = o.As(WinBluetoothTable.IAsyncInfo);
        using var reg = ct.Register(() => { try { info.Call(WinBluetoothTable.IAsyncInfo_Cancel); } catch (Exception) { } done.TrySetCanceled(ct); });
        int s = await done.Task;
        if (s != 1) throw new LinkLostException("Windows gave up (" + s + ", " + info.Int(WinBluetoothTable.IAsyncInfo_get_ErrorCode).ToString("x8") + ")");
        return o.Obj(WinBluetoothTable.IAsyncOperation_GetResults);
    }
}

/// <summary>The object Windows calls: four methods and a number that finds ours again. Windows may keep it longer than we do, so
/// its memory lives until the last one lets go.</summary>
sealed unsafe class WinHandler : IDisposable
{
    static readonly Guid Unknown = new("00000000-0000-0000-c000-000000000046"), Agile = new("94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90");
    static readonly void** Table = MakeTable();

    [StructLayout(LayoutKind.Sequential)]
    struct Body { public void** Table; public int Count; public nint Self; public Guid Id; }

    sealed class Target(Action<nint, nint> call) { public Action<nint, nint> Call = call; }

    Body* _b;
    public nint P => (nint)_b;

    public WinHandler(Guid id, Action<nint, nint> call)
    {
        _b = (Body*)NativeMemory.Alloc((nuint)sizeof(Body));
        *_b = new Body { Table = Table, Count = 1, Self = GCHandle.ToIntPtr(GCHandle.Alloc(new Target(call))), Id = id };
    }

    public void Dispose()
    {
        var b = _b;
        _b = null;
        if (b != null) Marshal.Release((nint)b);
        GC.SuppressFinalize(this);
    }
    ~WinHandler() => Dispose();

    static void** MakeTable()
    {
        var t = (void**)NativeMemory.Alloc(4, (nuint)sizeof(void*));
        t[0] = (delegate* unmanaged[Stdcall]<Body*, Guid*, nint*, int>)&Query;
        t[1] = (delegate* unmanaged[Stdcall]<Body*, uint>)&AddRef;
        t[2] = (delegate* unmanaged[Stdcall]<Body*, uint>)&Release;
        t[3] = (delegate* unmanaged[Stdcall]<Body*, nint, nint, int>)&Invoke;
        return t;
    }

    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvStdcall)])]
    static int Query(Body* b, Guid* id, nint* o)
    {
        if (*id == Unknown || *id == Agile || *id == b->Id) { Interlocked.Increment(ref b->Count); *o = (nint)b; return 0; }
        *o = 0;
        return unchecked((int)0x80004002);
    }
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvStdcall)])]
    static uint AddRef(Body* b) => (uint)Interlocked.Increment(ref b->Count);
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvStdcall)])]
    static uint Release(Body* b)
    {
        int n = Interlocked.Decrement(ref b->Count);
        if (n == 0) { GCHandle.FromIntPtr(b->Self).Free(); NativeMemory.Free(b); }
        return (uint)n;
    }
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvStdcall)])]
    static int Invoke(Body* b, nint sender, nint args)
    {
        try { ((Target)GCHandle.FromIntPtr(b->Self).Target!).Call(sender, args); }
        catch (Exception) { }       // nothing may escape into Windows
        return 0;
    }
}

static unsafe partial class WinRt
{
    [LibraryImport("combase.dll")] private static partial int WindowsCreateString(char* s, uint n, out nint h);
    [LibraryImport("combase.dll")] internal static partial int WindowsDeleteString(nint h);
    [LibraryImport("combase.dll")] internal static partial char* WindowsGetStringRawBuffer(nint h, uint* n);
    [LibraryImport("combase.dll")] private static partial int RoGetActivationFactory(nint name, in Guid id, out nint factory);
    [LibraryImport("combase.dll")] private static partial int RoActivateInstance(nint name, out nint o);
    [LibraryImport("ole32.dll")] private static partial int CoIncrementMTAUsage(out nint cookie);

    static readonly Lazy<int> Ready = new(() => CoIncrementMTAUsage(out _));

    static T Named<T>(string name, Func<nint, T> f)
    {
        _ = Ready.Value;
        nint h;
        fixed (char* c = name) Marshal.ThrowExceptionForHR(WindowsCreateString(c, (uint)name.Length, out h));
        try { return f(h); }
        finally { WindowsDeleteString(h); }
    }
    public static WinObject Factory(string name, Guid id) => Named(name, h => { Marshal.ThrowExceptionForHR(RoGetActivationFactory(h, in id, out var p)); return new WinObject(p); });
    public static WinObject New(string name) => Named(name, h => { Marshal.ThrowExceptionForHR(RoActivateInstance(h, out var p)); return new WinObject(p); });
}
