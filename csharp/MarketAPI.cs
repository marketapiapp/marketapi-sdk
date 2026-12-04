// Market Data API client for C# / .NET 6+ (standard library only: HttpClient, System.Text.Json, ClientWebSocket).
// Add this file to your project.
//
//   using MarketApi;
//   var api = new MarketAPI("mdp_live_...");
//   foreach (var q in await api.LatestAsync(new[] { "EURUSD", "XAUUSD" }))
//       Console.WriteLine($"{q.GetProperty("symbol")} {q.GetProperty("bid")}");
//   await foreach (var bar in api.BarsAsync("EURUSD", "H1", "2026-09-01", "2026-09-08"))   // every page
//       Console.WriteLine($"{bar.GetProperty("time")} {bar.GetProperty("close")}");
//   await foreach (var m in api.StreamAsync(new[] { "EURUSD" }, cancellationToken: cts.Token))
//       Console.WriteLine(m);
//
// Answers are System.Text.Json JsonElement values: read prices with GetDecimal() (exact) or GetString().
#nullable enable
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using System.Net.WebSockets;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

namespace MarketApi
{
    /// <summary>An API error answer (RFC 9457 problem details), or a network failure (Status 0).</summary>
    public sealed class MarketAPIException : Exception
    {
        public int Status { get; }
        public string Code { get; }
        public string Detail { get; }
        public string RequestId { get; }

        public MarketAPIException(int status, string code, string detail, string requestId = "")
            : base($"{status} {code}: {detail}")
        {
            Status = status;
            Code = code;
            Detail = detail;
            RequestId = requestId ?? "";
        }
    }

    public sealed class MarketAPI
    {
        public const string Version = "1.1.0";
        public const string DefaultBase = "https://api.marketapi.app/v1";

        private readonly string? _apiKey;
        private readonly string _baseUrl;
        private readonly HttpClient _http;
        private readonly int _retries;

        public MarketAPI(string? apiKey, string baseUrl = DefaultBase, TimeSpan? timeout = null, int retries = 3,
                         HttpClient? httpClient = null)
        {
            _apiKey = apiKey;
            _baseUrl = baseUrl.TrimEnd('/');
            _retries = retries;
            _http = httpClient ?? new HttpClient { Timeout = timeout ?? TimeSpan.FromSeconds(30) };
        }

        // ------------------------------------------------------------------ low level
        private static string Encode(IDictionary<string, object?>? p)
        {
            if (p == null) return "";
            var parts = new List<string>();
            foreach (var kv in p.OrderBy(k => k.Key, StringComparer.Ordinal))
            {
                string? s = kv.Value switch
                {
                    null => null,
                    bool b => b ? "true" : null,
                    string str => str,
                    IEnumerable<string> list => string.Join(",", list),
                    DateTime d => d.ToUniversalTime().ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture),
                    IFormattable f => f.ToString(null, CultureInfo.InvariantCulture),
                    _ => kv.Value.ToString(),
                };
                if (string.IsNullOrEmpty(s)) continue;
                parts.Add(Uri.EscapeDataString(kv.Key) + "=" + Uri.EscapeDataString(s));
            }
            return string.Join("&", parts);
        }

        /// <summary>Calls one endpoint (path like "/prices/latest") and returns its JSON answer.</summary>
        public async Task<JsonElement> GetAsync(string path, IDictionary<string, object?>? query = null, bool auth = true,
                                                CancellationToken cancellationToken = default)
        {
            var qs = Encode(query);
            var url = _baseUrl + path + (qs.Length > 0 ? "?" + qs : "");
            if (auth && string.IsNullOrEmpty(_apiKey))
                throw new MarketAPIException(401, "unauthenticated", "an API key is required for this endpoint");
            MarketAPIException? last = null;
            for (var attempt = 0; attempt <= _retries; attempt++)
            {
                using var req = new HttpRequestMessage(HttpMethod.Get, url);
                req.Headers.TryAddWithoutValidation("Accept", "application/json");
                req.Headers.TryAddWithoutValidation("User-Agent", "marketapi-csharp/" + Version);
                if (auth) req.Headers.TryAddWithoutValidation("Authorization", "Bearer " + _apiKey);
                HttpResponseMessage resp;
                try
                {
                    resp = await _http.SendAsync(req, cancellationToken).ConfigureAwait(false);
                }
                catch (HttpRequestException e)
                {
                    last = new MarketAPIException(0, "network_error", e.Message);
                    if (attempt < _retries)
                    {
                        await Task.Delay(TimeSpan.FromSeconds(1 << attempt), cancellationToken).ConfigureAwait(false);
                        continue;
                    }
                    throw last;
                }
                catch (TaskCanceledException) when (!cancellationToken.IsCancellationRequested)
                {
                    last = new MarketAPIException(0, "timeout", "no answer in time");
                    if (attempt < _retries) continue;
                    throw last;
                }
                using (resp)
                {
                    var body = await resp.Content.ReadAsStringAsync().ConfigureAwait(false);
                    var status = (int)resp.StatusCode;
                    if (status < 300)
                    {
                        if (string.IsNullOrWhiteSpace(body)) body = "{}";
                        using var doc = JsonDocument.Parse(body);
                        return doc.RootElement.Clone();
                    }
                    string code = "http_error", detail = "HTTP " + status, rid = "";
                    try
                    {
                        using var doc = JsonDocument.Parse(body);
                        var root = doc.RootElement;
                        if (root.ValueKind == JsonValueKind.Object)
                        {
                            if (root.TryGetProperty("code", out var c) && c.ValueKind == JsonValueKind.String) code = c.GetString()!;
                            if (root.TryGetProperty("detail", out var d) && d.ValueKind == JsonValueKind.String) detail = d.GetString()!;
                            if (root.TryGetProperty("request_id", out var r) && r.ValueKind == JsonValueKind.String) rid = r.GetString()!;
                        }
                    }
                    catch (JsonException)
                    {
                        // not JSON
                    }
                    last = new MarketAPIException(status, code, detail, rid);
                    if ((status == 429 || status >= 500) && attempt < _retries)
                    {
                        var wait = TimeSpan.FromSeconds(1 << attempt);
                        if (resp.Headers.TryGetValues("Retry-After", out var ra) &&
                            double.TryParse(ra.FirstOrDefault(), NumberStyles.Float, CultureInfo.InvariantCulture, out var secs))
                            wait = TimeSpan.FromSeconds(Math.Max(0, secs));
                        await Task.Delay(wait, cancellationToken).ConfigureAwait(false);
                        continue;
                    }
                    throw last;
                }
            }
            throw last ?? new MarketAPIException(0, "network_error", "no response");
        }

        /// <summary>Every row of a listing endpoint, page after page (stop by breaking out of the loop).</summary>
        public async IAsyncEnumerable<JsonElement> PagesAsync(string path, IDictionary<string, object?> query,
                                                               [EnumeratorCancellation] CancellationToken cancellationToken = default)
        {
            var p = new Dictionary<string, object?>(query);
            while (true)
            {
                var page = await GetAsync(path, p, true, cancellationToken).ConfigureAwait(false);
                if (page.TryGetProperty("data", out var data) && data.ValueKind == JsonValueKind.Array)
                    foreach (var row in data.EnumerateArray()) yield return row;
                if (!page.TryGetProperty("next_cursor", out var next) || next.ValueKind != JsonValueKind.String ||
                    string.IsNullOrEmpty(next.GetString())) yield break;
                p["cursor"] = next.GetString();
            }
        }

        private async Task<List<JsonElement>> AllAsync(string path, IDictionary<string, object?> query, CancellationToken ct)
        {
            var list = new List<JsonElement>();
            await foreach (var r in PagesAsync(path, query, ct).ConfigureAwait(false)) list.Add(r);
            return list;
        }

        private static List<JsonElement> Data(JsonElement answer)
        {
            var list = new List<JsonElement>();
            if (answer.TryGetProperty("data", out var data) && data.ValueKind == JsonValueKind.Array)
                list.AddRange(data.EnumerateArray());
            return list;
        }

        private static string Day(string s) => s.Length == 10 ? s + "T00:00:00Z" : s;

        private static Dictionary<string, object?> Q(params (string, object?)[] kv) =>
            kv.ToDictionary(x => x.Item1, x => x.Item2);

        // ------------------------------------------------------------------ endpoints
        public async Task<List<JsonElement>> LatestAsync(IEnumerable<string> symbols, CancellationToken ct = default) =>
            Data(await GetAsync("/prices/latest", Q(("symbols", symbols.ToArray())), true, ct).ConfigureAwait(false));

        /// <summary>Candles from..to (YYYY-MM-DD or ISO 8601), every page.</summary>
        public IAsyncEnumerable<JsonElement> BarsAsync(string symbol, string timeframe, string from, string to,
                                                       CancellationToken ct = default) =>
            PagesAsync("/bars", Q(("symbol", symbol), ("timeframe", timeframe), ("from", Day(from)), ("to", Day(to)),
                                  ("limit", 10000)), ct);

        public IAsyncEnumerable<JsonElement> TicksAsync(string symbol, string from, string to, CancellationToken ct = default) =>
            PagesAsync("/ticks", Q(("symbol", symbol), ("from", Day(from)), ("to", Day(to)), ("limit", 10000)), ct);

        public Task<List<JsonElement>> SymbolsAsync(string? q = null, string? assetClass = null, CancellationToken ct = default) =>
            AllAsync("/symbols", Q(("q", q), ("asset_class", assetClass)), ct);

        public Task<JsonElement> SymbolAsync(string name, CancellationToken ct = default) =>
            GetAsync("/symbols/" + Uri.EscapeDataString(name), null, true, ct);

        public async Task<List<JsonElement>> MarketStatusAsync(IEnumerable<string> symbols, CancellationToken ct = default) =>
            Data(await GetAsync("/market-status", Q(("symbols", symbols.ToArray())), true, ct).ConfigureAwait(false));

        public Task<JsonElement> AccountAsync(CancellationToken ct = default) => GetAsync("/account", null, true, ct);

        /// <summary>Economic calendar releases (when offered; credits per record). from/to: YYYY-MM-DD or "today"
        /// etc.; importance: the lowest wanted (3 = high only, 0 = all).</summary>
        public Task<List<JsonElement>> CalendarAsync(string from = "today", string? to = null,
                                                     IEnumerable<string>? countries = null, int importance = 0,
                                                     CancellationToken ct = default) =>
            AllAsync("/calendar", Q(("from", from), ("to", to), ("country", countries?.ToArray()),
                                    ("importance", importance > 0 ? (object?)importance : null), ("limit", 500)), ct);

        /// <summary>Technical indicators offered, with their parameters. Free.</summary>
        public async Task<List<JsonElement>> IndicatorsAsync(CancellationToken ct = default) =>
            Data(await GetAsync("/indicators", null, true, ct).ConfigureAwait(false));

        /// <summary>One indicator's values per candle, e.g. IndicatorAsync("EURUSD", "H1", "rsi",
        /// new Dictionary&lt;string, object?&gt; { ["period"] = 14 }).</summary>
        public Task<JsonElement> IndicatorAsync(string symbol, string timeframe, string id,
                                                IDictionary<string, object?>? parameters = null, int limit = 100,
                                                CancellationToken ct = default)
        {
            var p = new Dictionary<string, object?>(parameters ?? new Dictionary<string, object?>())
            {
                ["symbol"] = symbol, ["timeframe"] = timeframe, ["id"] = id, ["limit"] = limit,
            };
            return GetAsync("/indicator", p, true, ct);
        }

        /// <summary>Screener figures of every ticker matching the filters (min_&lt;figure&gt;, max_&lt;figure&gt;,
        /// market, sort ...).</summary>
        public Task<List<JsonElement>> ScreenerAsync(IDictionary<string, object?>? filters = null, CancellationToken ct = default)
        {
            var p = new Dictionary<string, object?>(filters ?? new Dictionary<string, object?>());
            if (!p.ContainsKey("limit")) p["limit"] = 100;
            return AllAsync("/screener", p, ct);
        }

        public Task<JsonElement> FundamentalsAsync(string symbol, string period = "annual", string? statement = null,
                                                   int limit = 5, CancellationToken ct = default) =>
            GetAsync("/fundamentals", Q(("symbol", symbol), ("period", period), ("statement", statement), ("limit", limit)),
                     true, ct);

        public Task<JsonElement> CompanyAsync(string symbol, CancellationToken ct = default) =>
            GetAsync("/company", Q(("symbol", symbol)), true, ct);

        public Task<JsonElement> ValuationAsync(string symbol, CancellationToken ct = default) =>
            GetAsync("/valuation", Q(("symbol", symbol)), true, ct);

        /// <summary>Delayed prices from the free tier (no key needed).</summary>
        public async Task<List<JsonElement>> FreeLatestAsync(IEnumerable<string> symbols, CancellationToken ct = default) =>
            Data(await GetAsync("/free/prices/latest", Q(("symbols", symbols.ToArray())), false, ct).ConfigureAwait(false));

        // ------------------------------------------------------------------ live stream
        /// <summary>Live quotes (and candles with bars, e.g. new[] { "M1" }, when offered) until cancelled. Each
        /// message has "type": "quote" or "bar".</summary>
        public async IAsyncEnumerable<JsonElement> StreamAsync(IEnumerable<string> symbols, IEnumerable<string>? bars = null,
                                                               [EnumeratorCancellation] CancellationToken cancellationToken = default)
        {
            var url = new Uri(_baseUrl.Replace("https://", "wss://").Replace("http://", "ws://") + "/stream");
            using var ws = new ClientWebSocket();
            ws.Options.SetRequestHeader("Authorization", "Bearer " + _apiKey);
            await ws.ConnectAsync(url, cancellationToken).ConfigureAwait(false);
            var sub = new Dictionary<string, object> { ["action"] = "subscribe", ["symbols"] = symbols.ToArray() };
            if (bars != null) sub["bars"] = bars.ToArray();
            var subBytes = Encoding.UTF8.GetBytes(JsonSerializer.Serialize(sub));
            await ws.SendAsync(new ArraySegment<byte>(subBytes), WebSocketMessageType.Text, true, cancellationToken)
                    .ConfigureAwait(false);
            var buf = new byte[64 * 1024];
            using var ms = new System.IO.MemoryStream();
            while (ws.State == WebSocketState.Open && !cancellationToken.IsCancellationRequested)
            {
                ms.SetLength(0);
                WebSocketReceiveResult res;
                do
                {
                    res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), cancellationToken).ConfigureAwait(false);
                    if (res.MessageType == WebSocketMessageType.Close) yield break;
                    ms.Write(buf, 0, res.Count);
                } while (!res.EndOfMessage);
                using var doc = JsonDocument.Parse(ms.ToArray());
                var msg = doc.RootElement;
                var type = msg.TryGetProperty("type", out var t) ? t.GetString() : null;
                var items = type == "batch" && msg.TryGetProperty("data", out var d) && d.ValueKind == JsonValueKind.Array
                    ? d.EnumerateArray().Select(x => x.Clone()).ToList()
                    : new List<JsonElement> { msg.Clone() };
                foreach (var m in items)
                {
                    var mt = m.TryGetProperty("type", out var x) ? x.GetString() : null;
                    if (mt == "quote" || mt == "bar") yield return m;
                    else if (mt == "error")
                        throw new MarketAPIException(400,
                            m.TryGetProperty("code", out var c) ? c.GetString() ?? "stream_error" : "stream_error",
                            m.TryGetProperty("detail", out var dt) ? dt.GetString() ?? "" : "");
                }
            }
        }
    }
}
