// Aether Card Manager, GPL-3.0-or-later.
// BlueRetros over Windows' own Bluetooth. Listening is passive: it sends nothing. Only BlueRetros are looked at; the names and
// addresses of other devices nearby are dropped where they arrive.
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using static VibeMenuCardManager.Core.Adapter.WinBluetoothTable;

namespace VibeMenuCardManager.Core.Adapter;

[SupportedOSPlatform("windows")]
public sealed class WinBluetooth : IBlueRetroRadio, IDisposable
{
    const int Uncached = 1, WithResponse = 0;
    readonly object _lock = new();
    WinObject? _watcher;
    WinHandler? _received, _stopped;
    volatile bool _listening;

    public event Action<Heard>? Found;

    public async Task<RadioState> State(CancellationToken ct)
    {
        try
        {
            using var f = WinRt.Factory("Windows.Devices.Bluetooth.BluetoothAdapter", IBluetoothAdapterStatics);
            using var op = f.Obj(IBluetoothAdapterStatics_GetDefaultAsync);
            using var a = await op.Later(BluetoothAdapterReady, ct);
            if (!a.Is || a.Byte(IBluetoothAdapter_get_IsLowEnergySupported) == 0) return RadioState.None;
            using var op2 = a.Obj(IBluetoothAdapter_GetRadioAsync);
            using var r = await op2.Later(RadioReady, ct);
            return r.Is && r.Int(IRadio_get_State) == 1 ? RadioState.On : RadioState.Off;
        }
        catch (Exception e) when (e is LinkLostException or COMException or DllNotFoundException or EntryPointNotFoundException) { return RadioState.None; }
    }

    public void Listen()
    {
        lock (_lock)
        {
            if (_listening) return;
            Close();
            _watcher = WinRt.New("Windows.Devices.Bluetooth.Advertisement.BluetoothLEAdvertisementWatcher").As(IBluetoothLEAdvertisementWatcher);
            _received = new WinHandler(ReceivedHandler, (_, a) => OnReceived(a));
            _stopped = new WinHandler(StoppedHandler, (_, _) => _listening = false);       // Bluetooth went off: the next Listen starts anew
            _watcher.Add(IBluetoothLEAdvertisementWatcher_add_Received, _received);
            _watcher.Add(IBluetoothLEAdvertisementWatcher_add_Stopped, _stopped);
            _watcher.Call(IBluetoothLEAdvertisementWatcher_put_ScanningMode, 0);           // passive
            _watcher.Call(IBluetoothLEAdvertisementWatcher_Start);
            _listening = true;
        }
    }

    public void Quiet() { lock (_lock) { if (_listening) try { _watcher!.Call(IBluetoothLEAdvertisementWatcher_Stop); } catch (LinkLostException) { } _listening = false; } }

    void Close() { _watcher?.Dispose(); _received?.Dispose(); _stopped?.Dispose(); _watcher = null; _received = _stopped = null; }
    public void Dispose() { Quiet(); lock (_lock) Close(); }

    int _all;
    /// <summary>Announcements of any device since the start, names unread: shows that this PC hears at all.</summary>
    public int HeardAnything => Volatile.Read(ref _all);

    void OnReceived(nint args)
    {
        Interlocked.Increment(ref _all);
        Marshal.AddRef(args);
        using var a = new WinObject(args);
        using var ad = a.Obj(IBluetoothLEAdvertisementReceivedEventArgs_get_Advertisement);
        string name = ad.Text(IBluetoothLEAdvertisement_get_LocalName);
        if (!name.StartsWith("BlueRetro", StringComparison.Ordinal)) return;
        Found?.Invoke(new(a.ULong(IBluetoothLEAdvertisementReceivedEventArgs_get_BluetoothAddress), name, a.Short(IBluetoothLEAdvertisementReceivedEventArgs_get_RawSignalStrengthInDBm)));
    }

    public async Task<IBlueRetroLink> Connect(ulong id, CancellationToken ct)
    {
        try
        {
            using var f = WinRt.Factory("Windows.Devices.Bluetooth.BluetoothLEDevice", IBluetoothLEDeviceStatics);
            using var op = f.Obj(IBluetoothLEDeviceStatics_FromBluetoothAddressAsync, id);
            var d = await op.Later(BluetoothLEDeviceReady, ct);
            if (!d.Is) throw new LinkLostException("Windows no longer knows the adapter");
            var link = new Link(d, id);
            try { await link.Open(ct); return link; }
            catch { await link.DisposeAsync(); throw; }
        }
        catch (COMException e) { throw new LinkLostException(e.Message); }
    }

    sealed class Link(WinObject device, ulong id) : IBlueRetroLink
    {
        public ulong Id => id;
        readonly Dictionary<int, WinObject> _places = [];
        WinObject? _service, _session;
        readonly WinObject _bytes = WinRt.Factory("Windows.Security.Cryptography.CryptographicBuffer", ICryptographicBufferStatics);
        readonly SemaphoreSlim _one = new(1);
        bool _closed;

        public int MaxWrite { get; private set; } = 20;
        public bool Up { get { try { return !_closed && device.Int(IBluetoothLEDevice_get_ConnectionStatus) == 1; } catch (Exception e) when (e is LinkLostException or ObjectDisposedException) { return false; } } }

        /// <summary>Asks the adapter itself for its service and places, never what Windows remembers of it.</summary>
        public async Task Open(CancellationToken ct)
        {
            using var d3 = device.As(IBluetoothLEDevice3);
            using var op = d3.Obj(IBluetoothLEDevice3_GetGattServicesForUuidWithCacheModeAsync, BlueRetroService.Id, Uncached);
            using var r = await op.Later(GattDeviceServicesResultReady, ct);
            Good(r.Int(IGattDeviceServicesResult_get_Status), "service");
            using var list = r.Obj(IGattDeviceServicesResult_get_Services);
            if (list.Int(7) == 0) throw new LinkLostException("the adapter didn't show its service");
            _service = list.Obj(6, 0);
            using var s3 = _service.As(IGattDeviceService3);
            _session = s3.Obj(IGattDeviceService3_get_Session);
            _session.CallByte(IGattSession_put_MaintainConnection, 1);
            using var op2 = s3.Obj(IGattDeviceService3_GetCharacteristicsWithCacheModeAsync, Uncached);
            using var r2 = await op2.Later(GattCharacteristicsResultReady, ct);
            Good(r2.Int(IGattCharacteristicsResult_get_Status), "places");
            using var all = r2.Obj(IGattCharacteristicsResult_get_Characteristics);
            for (int i = 0, n = all.Int(7); i < n; i++)
            {
                var c = all.Obj(6, i);
                var uuid = c.Guid(IGattCharacteristic_get_Uuid);
                int k = uuid.ToByteArray()[15];
                if (uuid == BlueRetroService.Place(k) && _places.TryAdd(k, c)) continue;
                c.Dispose();
            }
            MaxWrite = Math.Max(20, (_session.Short(IGattSession_get_MaxPduSize) & 0xFFFF) - 3);
        }

        static void Good(int status, string what) { if (status != 0) throw new LinkLostException($"{what}: status {status}"); }
        WinObject Place(int n) => !_closed && _places.TryGetValue(n, out var c) ? c : throw new LinkLostException("place " + n + " is missing");

        public async Task<byte[]> Read(int place, CancellationToken ct)
        {
            await _one.WaitAsync(ct);
            try
            {
                using var op = Place(place).Obj(IGattCharacteristic_ReadValueWithCacheModeAsync, Uncached);
                using var r = await op.Later(GattReadResultReady, ct);
                Good(r.Int(IGattReadResult_get_Status), "read " + place);
                using var b = r.Obj(IGattReadResult_get_Value);
                return _bytes.ToBytes(ICryptographicBufferStatics_CopyToByteArray, b);
            }
            catch (ObjectDisposedException) { throw new LinkLostException("closed"); }
            finally { _one.Release(); }
        }

        public async Task Write(int place, ReadOnlyMemory<byte> data, CancellationToken ct)
        {
            await _one.WaitAsync(ct);
            try
            {
                using var c3 = Place(place).As(IGattCharacteristic3);
                using var b = _bytes.FromBytes(ICryptographicBufferStatics_CreateFromByteArray, data.Span);
                using var op = c3.Obj(IGattCharacteristic3_WriteValueWithResultAndOptionAsync, b, WithResponse);
                using var r = await op.Later(GattWriteResultReady, ct);
                Good(r.Int(IGattWriteResult_get_Status), "write " + place);
            }
            catch (ObjectDisposedException) { throw new LinkLostException("closed"); }
            finally { _one.Release(); }
        }

        /// <summary>Closes all of it: Windows keeps the connection as long as one part is open, and the adapter stays silent.</summary>
        public ValueTask DisposeAsync()
        {
            if (_closed) return ValueTask.CompletedTask;
            _closed = true;
            foreach (var c in _places.Values) c.Dispose();
            foreach (var o in new[] { _session, _service, device })
                if (o != null) { try { using var x = o.As(IClosable); x.Call(IClosable_Close); } catch (Exception e) when (e is LinkLostException or ObjectDisposedException) { } o.Dispose(); }
            _bytes.Dispose();
            return ValueTask.CompletedTask;
        }
    }
}
