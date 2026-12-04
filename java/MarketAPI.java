// Market Data API client for Java 11+ (standard library only: java.net.http). Save it as marketapi/MarketAPI.java
// in your source folder and import marketapi.MarketAPI.
//
//   MarketAPI api = new MarketAPI("mdp_live_...");
//   List<Map<String, Object>> quotes = api.latest(List.of("EURUSD", "XAUUSD"));
//   api.bars("EURUSD", "H1", "2026-09-01", "2026-09-08", bar -> {       // every page, one candle at a time
//       System.out.println(bar.get("time") + " " + bar.get("close"));
//       return true;                                                    // false stops early
//   });
//   var stream = api.stream(List.of("EURUSD"), null, msg -> System.out.println(msg), Throwable::printStackTrace);
//
// Answers are the API's JSON as Map / List; numbers are BigDecimal (exact, never rounded).
package marketapi;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.WebSocket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.function.Consumer;
import java.util.function.Predicate;

public final class MarketAPI {
    public static final String VERSION = "1.1.0";
    public static final String DEFAULT_BASE = "https://api.marketapi.app/v1";

    /** An API error answer (RFC 9457 problem details), or a network failure (status 0). */
    public static final class MarketAPIException extends RuntimeException {
        private static final long serialVersionUID = 1L;
        public final int status;
        public final String code, detail, requestId;

        public MarketAPIException(int status, String code, String detail, String requestId) {
            super(status + " " + code + ": " + detail);
            this.status = status;
            this.code = code;
            this.detail = detail;
            this.requestId = requestId == null ? "" : requestId;
        }
    }

    private final String apiKey;
    private final String baseUrl;
    private final HttpClient http;
    private final Duration timeout;
    private final int retries;

    public MarketAPI(String apiKey) {
        this(apiKey, DEFAULT_BASE, Duration.ofSeconds(30), 3);
    }

    public MarketAPI(String apiKey, String baseUrl, Duration timeout, int retries) {
        this.apiKey = apiKey;
        this.baseUrl = baseUrl.replaceAll("/+$", "");
        this.timeout = timeout;
        this.retries = retries;
        this.http = HttpClient.newBuilder().connectTimeout(timeout).build();
    }

    // ------------------------------------------------------------------ low level
    /** Query parameters: null, "", false and empty lists are left out; lists are joined with commas. */
    public static Map<String, Object> params(Object... kv) {
        Map<String, Object> m = new TreeMap<>();
        for (int i = 0; i + 1 < kv.length; i += 2) m.put(String.valueOf(kv[i]), kv[i + 1]);
        return m;
    }

    private static String encode(Map<String, Object> p) {
        StringBuilder sb = new StringBuilder();
        if (p == null) return "";
        for (Map.Entry<String, Object> e : new TreeMap<>(p).entrySet()) {
            Object v = e.getValue();
            String s;
            if (v == null || Boolean.FALSE.equals(v)) continue;
            if (v instanceof Collection) {
                List<String> parts = new ArrayList<>();
                for (Object x : (Collection<?>) v) parts.add(String.valueOf(x));
                s = String.join(",", parts);
            } else {
                s = String.valueOf(v);
            }
            if (s.isEmpty()) continue;
            sb.append(sb.length() == 0 ? "" : "&").append(URLEncoder.encode(e.getKey(), StandardCharsets.UTF_8))
              .append('=').append(URLEncoder.encode(s, StandardCharsets.UTF_8));
        }
        return sb.toString();
    }

    /** Calls one endpoint (path like "/prices/latest") and returns its JSON answer. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> get(String path, Map<String, Object> params, boolean auth) {
        String qs = encode(params);
        String url = baseUrl + path + (qs.isEmpty() ? "" : "?" + qs);
        if (auth && (apiKey == null || apiKey.isEmpty()))
            throw new MarketAPIException(401, "unauthenticated", "an API key is required for this endpoint", "");
        MarketAPIException last = null;
        for (int attempt = 0; attempt <= retries; attempt++) {
            HttpRequest.Builder b = HttpRequest.newBuilder(URI.create(url)).timeout(timeout).GET()
                .header("Accept", "application/json").header("User-Agent", "marketapi-java/" + VERSION);
            if (auth) b.header("Authorization", "Bearer " + apiKey);
            HttpResponse<String> r;
            try {
                r = http.send(b.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            } catch (IOException e) {
                last = new MarketAPIException(0, "network_error", String.valueOf(e.getMessage()), "");
                if (attempt < retries) { sleep(1000L << attempt); continue; }
                throw last;
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new MarketAPIException(0, "interrupted", "interrupted", "");
            }
            int st = r.statusCode();
            String body = r.body() == null ? "" : r.body();
            if (st < 300) {
                if (body.isBlank()) return new LinkedHashMap<>();
                Object v = Json.parse(body);
                if (!(v instanceof Map)) throw new MarketAPIException(st, "bad_json", "unexpected answer", "");
                return (Map<String, Object>) v;
            }
            Map<String, Object> p = new LinkedHashMap<>();
            try {
                Object v = Json.parse(body);
                if (v instanceof Map) p = (Map<String, Object>) v;
            } catch (RuntimeException ignored) {
                // not JSON
            }
            last = new MarketAPIException(st, str(p.get("code"), "http_error"), str(p.get("detail"), "HTTP " + st),
                                          str(p.get("request_id"), ""));
            if ((st == 429 || st >= 500) && attempt < retries) {
                long ms = 1000L << attempt;
                try {
                    ms = (long) (Double.parseDouble(r.headers().firstValue("Retry-After").orElse("")) * 1000);
                } catch (NumberFormatException ignored) {
                    // keep the backoff
                }
                sleep(ms);
                continue;
            }
            throw last;
        }
        throw last != null ? last : new MarketAPIException(0, "network_error", "no response", "");
    }

    private static String str(Object o, String dflt) {
        return o == null ? dflt : String.valueOf(o);
    }

    private static void sleep(long ms) {
        try {
            Thread.sleep(Math.max(0, ms));
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    /** Walks every page of a listing endpoint; fn returns false to stop early. */
    public void pages(String path, Map<String, Object> params, Predicate<Map<String, Object>> fn) {
        Map<String, Object> p = new TreeMap<>(params == null ? Map.of() : params);
        while (true) {
            Map<String, Object> page = get(path, p, true);
            for (Map<String, Object> row : rows(page.get("data"))) if (!fn.test(row)) return;
            Object next = page.get("next_cursor");
            if (next == null || String.valueOf(next).isEmpty()) return;
            p.put("cursor", String.valueOf(next));
        }
    }

    /** Every row of a listing endpoint. */
    public List<Map<String, Object>> all(String path, Map<String, Object> params) {
        List<Map<String, Object>> out = new ArrayList<>();
        pages(path, params, r -> { out.add(r); return true; });
        return out;
    }

    @SuppressWarnings("unchecked")
    private static List<Map<String, Object>> rows(Object v) {
        List<Map<String, Object>> out = new ArrayList<>();
        if (v instanceof List) for (Object x : (List<Object>) v) if (x instanceof Map) out.add((Map<String, Object>) x);
        return out;
    }

    private static String day(String s) {
        return s != null && s.length() == 10 ? s + "T00:00:00Z" : s;
    }

    // ------------------------------------------------------------------ endpoints
    public List<Map<String, Object>> latest(List<String> symbols) {
        return rows(get("/prices/latest", params("symbols", symbols), true).get("data"));
    }

    /** Candles from..to (YYYY-MM-DD or ISO 8601), every page; fn returns false to stop. */
    public void bars(String symbol, String timeframe, String from, String to, Predicate<Map<String, Object>> fn) {
        pages("/bars", params("symbol", symbol, "timeframe", timeframe, "from", day(from), "to", day(to),
                              "limit", 10000), fn);
    }

    public void ticks(String symbol, String from, String to, Predicate<Map<String, Object>> fn) {
        pages("/ticks", params("symbol", symbol, "from", day(from), "to", day(to), "limit", 10000), fn);
    }

    /** Tickers; q (search text) and assetClass (e.g. "Forex") may be null. */
    public List<Map<String, Object>> symbols(String q, String assetClass) {
        return all("/symbols", params("q", q, "asset_class", assetClass));
    }

    public Map<String, Object> symbol(String name) {
        return get("/symbols/" + URLEncoder.encode(name, StandardCharsets.UTF_8).replace("+", "%20"), null, true);
    }

    public List<Map<String, Object>> marketStatus(List<String> symbols) {
        return rows(get("/market-status", params("symbols", symbols), true).get("data"));
    }

    public Map<String, Object> account() {
        return get("/account", null, true);
    }

    /** Economic calendar releases (when offered; credits per record). from/to: YYYY-MM-DD or "today" etc.;
     *  importance: the lowest wanted (3 = high only, 0 = all); countries may be null. */
    public List<Map<String, Object>> calendar(String from, String to, List<String> countries, int importance) {
        return all("/calendar", params("from", from, "to", to, "country", countries,
                                       "importance", importance > 0 ? importance : null, "limit", 500));
    }

    /** Technical indicators offered, with their parameters. Free. */
    public List<Map<String, Object>> indicators() {
        return rows(get("/indicators", null, true).get("data"));
    }

    /** One indicator's values per candle, e.g. indicator("EURUSD", "H1", "rsi", params("period", 14), 100). */
    public Map<String, Object> indicator(String symbol, String timeframe, String id, Map<String, Object> extra,
                                         int limit) {
        Map<String, Object> p = new TreeMap<>(extra == null ? Map.of() : extra);
        p.putAll(params("symbol", symbol, "timeframe", timeframe, "id", id, "limit", limit));
        return get("/indicator", p, true);
    }

    /** Screener figures of every ticker matching the filters (min_<figure>, max_<figure>, market, sort ...). */
    public List<Map<String, Object>> screener(Map<String, Object> filters) {
        Map<String, Object> p = new TreeMap<>(filters == null ? Map.of() : filters);
        p.putIfAbsent("limit", 100);
        return all("/screener", p);
    }

    public Map<String, Object> fundamentals(String symbol, String period, String statement, int limit) {
        return get("/fundamentals", params("symbol", symbol, "period", period, "statement", statement,
                                           "limit", limit), true);
    }

    public Map<String, Object> company(String symbol) {
        return get("/company", params("symbol", symbol), true);
    }

    public Map<String, Object> valuation(String symbol) {
        return get("/valuation", params("symbol", symbol), true);
    }

    /** Delayed prices from the free tier (no key needed). */
    public List<Map<String, Object>> freeLatest(List<String> symbols) {
        return rows(get("/free/prices/latest", params("symbols", symbols), false).get("data"));
    }

    // ------------------------------------------------------------------ live stream
    /** Live quotes (and candles with bars, e.g. List.of("M1"), when offered). Returns the WebSocket: close it with
     *  ws.sendClose(WebSocket.NORMAL_CLOSURE, "bye"). Messages arrive on onMessage as maps ("type": "quote" | "bar"). */
    @SuppressWarnings("unchecked")
    public WebSocket stream(List<String> symbols, List<String> bars, Consumer<Map<String, Object>> onMessage,
                            Consumer<Throwable> onError) {
        String url = baseUrl.replaceFirst("^http", "ws") + "/stream";
        Map<String, Object> sub = new LinkedHashMap<>();
        sub.put("action", "subscribe");
        sub.put("symbols", symbols);
        if (bars != null && !bars.isEmpty()) sub.put("bars", bars);
        WebSocket.Listener listener = new WebSocket.Listener() {
            private final StringBuilder buf = new StringBuilder();

            @Override
            public void onOpen(WebSocket ws) {
                ws.sendText(Json.write(sub), true);
                ws.request(1);
            }

            @Override
            public CompletionStage<?> onText(WebSocket ws, CharSequence data, boolean last) {
                buf.append(data);
                if (last) {
                    String text = buf.toString();
                    buf.setLength(0);
                    try {
                        Map<String, Object> msg = (Map<String, Object>) Json.parse(text);
                        List<Map<String, Object>> items = "batch".equals(msg.get("type")) ? rows(msg.get("data"))
                                                                                         : List.of(msg);
                        for (Map<String, Object> m : items) {
                            Object t = m.get("type");
                            if ("quote".equals(t) || "bar".equals(t)) onMessage.accept(m);
                            else if ("error".equals(t)) onError.accept(new MarketAPIException(400,
                                str(m.get("code"), "stream_error"), str(m.get("detail"), ""), ""));
                        }
                    } catch (RuntimeException e) {
                        onError.accept(e);
                    }
                }
                ws.request(1);
                return null;
            }

            @Override
            public void onError(WebSocket ws, Throwable error) {
                onError.accept(error);
            }
        };
        CompletableFuture<WebSocket> f = http.newWebSocketBuilder().header("Authorization", "Bearer " + apiKey)
            .connectTimeout(timeout).buildAsync(URI.create(url), listener);
        return f.join();
    }

    // ------------------------------------------------------------------ a small JSON reader and writer
    /** JSON: objects become LinkedHashMap, arrays ArrayList, numbers BigDecimal. */
    public static final class Json {
        private final String s;
        private int i;

        private Json(String s) {
            this.s = s;
        }

        public static Object parse(String text) {
            Json j = new Json(text);
            j.ws();
            Object v = j.value();
            j.ws();
            if (j.i != j.s.length()) throw j.err("trailing characters");
            return v;
        }

        private RuntimeException err(String why) {
            return new IllegalArgumentException("JSON " + why + " at " + i);
        }

        private void ws() {
            while (i < s.length() && Character.isWhitespace(s.charAt(i))) i++;
        }

        private Object value() {
            if (i >= s.length()) throw err("ends early");
            char c = s.charAt(i);
            if (c == '{') return object();
            if (c == '[') return array();
            if (c == '"') return string();
            if (s.startsWith("true", i)) { i += 4; return Boolean.TRUE; }
            if (s.startsWith("false", i)) { i += 5; return Boolean.FALSE; }
            if (s.startsWith("null", i)) { i += 4; return null; }
            return number();
        }

        private Map<String, Object> object() {
            Map<String, Object> m = new LinkedHashMap<>();
            i++;
            ws();
            if (i < s.length() && s.charAt(i) == '}') { i++; return m; }
            while (true) {
                ws();
                if (i >= s.length() || s.charAt(i) != '"') throw err("expected a key");
                String k = string();
                ws();
                if (i >= s.length() || s.charAt(i) != ':') throw err("expected :");
                i++;
                ws();
                m.put(k, value());
                ws();
                if (i >= s.length()) throw err("ends early");
                char c = s.charAt(i++);
                if (c == '}') return m;
                if (c != ',') throw err("expected , or }");
            }
        }

        private List<Object> array() {
            List<Object> a = new ArrayList<>();
            i++;
            ws();
            if (i < s.length() && s.charAt(i) == ']') { i++; return a; }
            while (true) {
                ws();
                a.add(value());
                ws();
                if (i >= s.length()) throw err("ends early");
                char c = s.charAt(i++);
                if (c == ']') return a;
                if (c != ',') throw err("expected , or ]");
            }
        }

        private String string() {
            StringBuilder sb = new StringBuilder();
            i++;
            while (i < s.length()) {
                char c = s.charAt(i++);
                if (c == '"') return sb.toString();
                if (c != '\\') { sb.append(c); continue; }
                if (i >= s.length()) break;
                char e = s.charAt(i++);
                switch (e) {
                    case 'n': sb.append('\n'); break;
                    case 't': sb.append('\t'); break;
                    case 'r': sb.append('\r'); break;
                    case 'b': sb.append('\b'); break;
                    case 'f': sb.append('\f'); break;
                    case 'u':
                        if (i + 4 > s.length()) throw err("bad escape");
                        sb.append((char) Integer.parseInt(s.substring(i, i + 4), 16));
                        i += 4;
                        break;
                    default: sb.append(e);
                }
            }
            throw err("unterminated string");
        }

        private BigDecimal number() {
            int start = i;
            while (i < s.length() && "+-0123456789.eE".indexOf(s.charAt(i)) >= 0) i++;
            if (start == i) throw err("unexpected character");
            return new BigDecimal(s.substring(start, i));
        }

        @SuppressWarnings("unchecked")
        public static String write(Object v) {
            if (v == null) return "null";
            if (v instanceof String) {
                StringBuilder sb = new StringBuilder("\"");
                for (char c : ((String) v).toCharArray()) {
                    if (c == '"' || c == '\\') sb.append('\\').append(c);
                    else if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
                }
                return sb.append('"').toString();
            }
            if (v instanceof Map) {
                List<String> parts = new ArrayList<>();
                for (Map.Entry<String, Object> e : ((Map<String, Object>) v).entrySet())
                    parts.add(write(e.getKey()) + ":" + write(e.getValue()));
                return "{" + String.join(",", parts) + "}";
            }
            if (v instanceof Collection) {
                List<String> parts = new ArrayList<>();
                for (Object x : (Collection<?>) v) parts.add(write(x));
                return "[" + String.join(",", parts) + "]";
            }
            return String.valueOf(v);
        }
    }
}
