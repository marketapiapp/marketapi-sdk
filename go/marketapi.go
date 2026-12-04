// Package marketapi is the Market Data API client for Go (standard library only, Go 1.21+).
//
//	api := marketapi.New("mdp_live_...")
//	quotes, err := api.Latest(ctx, []string{"EURUSD", "XAUUSD"})
//	err = api.Bars(ctx, "EURUSD", "H1", "2026-09-01", "2026-09-08", func(bar marketapi.Row) error {
//		fmt.Println(bar["time"], bar["close"])     // every page, one row at a time
//		return nil
//	})
//
// Answers are the API's JSON as maps (Row): numbers are float64 unless you call UseNumber(), which keeps prices as
// exact decimal strings (json.Number). Live streaming needs a WebSocket library; see the docs' stream section.
package marketapi

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"sort"
	"strconv"
	"strings"
	"time"
)

const Version = "1.1.0"

// DefaultBase is the API's address.
const DefaultBase = "https://api.marketapi.app/v1"

// Row is one record of an answer (a quote, a candle, a tick, a ticker, ...).
type Row = map[string]any

// Error is an API error answer (RFC 9457 problem details) or a network failure (Status 0).
type Error struct {
	Status    int
	Code      string
	Detail    string
	RequestID string
}

func (e *Error) Error() string { return fmt.Sprintf("%d %s: %s", e.Status, e.Code, e.Detail) }

// Client calls the API. Make one and share it; it is safe for concurrent use.
type Client struct {
	APIKey    string
	BaseURL   string
	HTTP      *http.Client
	Retries   int  // retries after a rate limit (429), a server error (5xx) or a network failure
	useNumber bool // keep numbers as json.Number
}

// New returns a client for the given API key.
func New(apiKey string) *Client {
	return &Client{APIKey: apiKey, BaseURL: DefaultBase, HTTP: &http.Client{Timeout: 30 * time.Second}, Retries: 3}
}

// UseNumber keeps numbers as json.Number (exact decimal text) instead of float64.
func (c *Client) UseNumber() *Client { c.useNumber = true; return c }

// Params are query parameters; nil, "", false and empty lists are left out, lists are joined with commas.
type Params map[string]any

func (p Params) encode() string {
	keys := make([]string, 0, len(p))
	for k := range p {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	q := url.Values{}
	for _, k := range keys {
		switch v := p[k].(type) {
		case nil:
		case string:
			if v != "" {
				q.Set(k, v)
			}
		case []string:
			if len(v) > 0 {
				q.Set(k, strings.Join(v, ","))
			}
		case bool:
			if v {
				q.Set(k, "true")
			}
		case int:
			q.Set(k, strconv.Itoa(v))
		case float64:
			q.Set(k, strconv.FormatFloat(v, 'f', -1, 64))
		case time.Time:
			q.Set(k, v.UTC().Format("2006-01-02T15:04:05Z"))
		default:
			q.Set(k, fmt.Sprint(v))
		}
	}
	return q.Encode()
}

// Get calls one endpoint (path like "/prices/latest") and decodes the JSON answer.
func (c *Client) Get(ctx context.Context, path string, params Params, auth bool) (Row, error) {
	u := strings.TrimRight(c.BaseURL, "/") + path
	if qs := params.encode(); qs != "" {
		u += "?" + qs
	}
	if auth && c.APIKey == "" {
		return nil, &Error{Status: 401, Code: "unauthenticated", Detail: "an API key is required for this endpoint"}
	}
	var last error
	for attempt := 0; attempt <= c.Retries; attempt++ {
		req, err := http.NewRequestWithContext(ctx, http.MethodGet, u, nil)
		if err != nil {
			return nil, err
		}
		req.Header.Set("Accept", "application/json")
		req.Header.Set("User-Agent", "marketapi-go/"+Version)
		if auth {
			req.Header.Set("Authorization", "Bearer "+c.APIKey)
		}
		resp, err := c.HTTP.Do(req)
		if err != nil {
			last = &Error{Status: 0, Code: "network_error", Detail: err.Error()}
			if ctx.Err() != nil {
				return nil, ctx.Err()
			}
			if attempt < c.Retries {
				if wait(ctx, time.Duration(1<<attempt)*time.Second) != nil {
					return nil, ctx.Err()
				}
				continue
			}
			return nil, last
		}
		body, _ := io.ReadAll(resp.Body)
		resp.Body.Close()
		if resp.StatusCode < 300 {
			out := Row{}
			if len(bytes.TrimSpace(body)) == 0 {
				return out, nil
			}
			dec := json.NewDecoder(bytes.NewReader(body))
			if c.useNumber {
				dec.UseNumber()
			}
			if err := dec.Decode(&out); err != nil {
				return nil, &Error{Status: resp.StatusCode, Code: "bad_json", Detail: err.Error()}
			}
			return out, nil
		}
		var p struct {
			Code      string `json:"code"`
			Detail    string `json:"detail"`
			RequestID string `json:"request_id"`
		}
		_ = json.Unmarshal(body, &p)
		if p.Code == "" {
			p.Code = "http_error"
		}
		if p.Detail == "" {
			p.Detail = http.StatusText(resp.StatusCode)
		}
		last = &Error{Status: resp.StatusCode, Code: p.Code, Detail: p.Detail, RequestID: p.RequestID}
		if (resp.StatusCode == 429 || resp.StatusCode >= 500) && attempt < c.Retries {
			d := time.Duration(1<<attempt) * time.Second
			if s, err := strconv.ParseFloat(resp.Header.Get("Retry-After"), 64); err == nil && s >= 0 {
				d = time.Duration(s * float64(time.Second))
			}
			if wait(ctx, d) != nil {
				return nil, ctx.Err()
			}
			continue
		}
		return nil, last
	}
	if last == nil {
		last = &Error{Status: 0, Code: "network_error", Detail: "no response"}
	}
	return nil, last
}

func wait(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

// ErrStop ends a Pages/Bars/Ticks/... walk early without an error.
var ErrStop = errors.New("stop")

// Pages walks every page of a listing endpoint, calling fn for each row.
func (c *Client) Pages(ctx context.Context, path string, params Params, fn func(Row) error) error {
	p := Params{}
	for k, v := range params {
		p[k] = v
	}
	for {
		page, err := c.Get(ctx, path, p, true)
		if err != nil {
			return err
		}
		for _, r := range rows(page["data"]) {
			if err := fn(r); err != nil {
				if errors.Is(err, ErrStop) {
					return nil
				}
				return err
			}
		}
		next, _ := page["next_cursor"].(string)
		if next == "" {
			return nil
		}
		p["cursor"] = next
	}
}

// All collects every row of a listing endpoint.
func (c *Client) All(ctx context.Context, path string, params Params) ([]Row, error) {
	var out []Row
	err := c.Pages(ctx, path, params, func(r Row) error { out = append(out, r); return nil })
	return out, err
}

func rows(v any) []Row {
	list, _ := v.([]any)
	out := make([]Row, 0, len(list))
	for _, x := range list {
		if r, ok := x.(map[string]any); ok {
			out = append(out, r)
		}
	}
	return out
}

func day(s string) string {
	if len(s) == 10 {
		return s + "T00:00:00Z"
	}
	return s
}

// Latest returns the latest price of each ticker.
func (c *Client) Latest(ctx context.Context, symbols []string) ([]Row, error) {
	r, err := c.Get(ctx, "/prices/latest", Params{"symbols": symbols}, true)
	if err != nil {
		return nil, err
	}
	return rows(r["data"]), nil
}

// Bars walks the candles from..to (YYYY-MM-DD or RFC 3339), every page.
func (c *Client) Bars(ctx context.Context, symbol, timeframe, from, to string, fn func(Row) error) error {
	return c.Pages(ctx, "/bars", Params{"symbol": symbol, "timeframe": timeframe, "from": day(from), "to": day(to),
		"limit": 10000}, fn)
}

// Ticks walks the ticks from..to, every page.
func (c *Client) Ticks(ctx context.Context, symbol, from, to string, fn func(Row) error) error {
	return c.Pages(ctx, "/ticks", Params{"symbol": symbol, "from": day(from), "to": day(to), "limit": 10000}, fn)
}

// Symbols lists the tickers (q: search text, assetClass: e.g. "Forex"; both optional).
func (c *Client) Symbols(ctx context.Context, q, assetClass string) ([]Row, error) {
	return c.All(ctx, "/symbols", Params{"q": q, "asset_class": assetClass})
}

// Symbol returns one ticker's details.
func (c *Client) Symbol(ctx context.Context, name string) (Row, error) {
	return c.Get(ctx, "/symbols/"+url.PathEscape(name), nil, true)
}

// MarketStatus says whether each ticker's market is open.
func (c *Client) MarketStatus(ctx context.Context, symbols []string) ([]Row, error) {
	r, err := c.Get(ctx, "/market-status", Params{"symbols": symbols}, true)
	if err != nil {
		return nil, err
	}
	return rows(r["data"]), nil
}

// Account returns the balance and plan of the key's account.
func (c *Client) Account(ctx context.Context) (Row, error) { return c.Get(ctx, "/account", nil, true) }

// Calendar returns economic calendar releases (when offered; credits per record). from/to: YYYY-MM-DD or
// "yesterday" / "today" / "tomorrow"; importance: the lowest wanted (3 = high only, 0 = all).
func (c *Client) Calendar(ctx context.Context, from, to string, countries []string, importance int) ([]Row, error) {
	p := Params{"from": from, "to": to, "country": countries, "limit": 500}
	if importance > 0 {
		p["importance"] = importance
	}
	return c.All(ctx, "/calendar", p)
}

// Indicators lists the technical indicators offered, with their parameters. Free.
func (c *Client) Indicators(ctx context.Context) ([]Row, error) {
	r, err := c.Get(ctx, "/indicators", nil, true)
	if err != nil {
		return nil, err
	}
	return rows(r["data"]), nil
}

// Indicator returns one indicator's values per candle, e.g. Indicator(ctx, "EURUSD", "H1", "rsi",
// Params{"period": 14}, 100).
func (c *Client) Indicator(ctx context.Context, symbol, timeframe, id string, params Params, limit int) (Row, error) {
	p := Params{"symbol": symbol, "timeframe": timeframe, "id": id, "limit": limit}
	for k, v := range params {
		p[k] = v
	}
	return c.Get(ctx, "/indicator", p, true)
}

// Screener returns the screener figures of every ticker matching the filters (min_<figure> / max_<figure>, market,
// symbols, trend, sort), all pages.
func (c *Client) Screener(ctx context.Context, filters Params) ([]Row, error) {
	p := Params{"limit": 100}
	for k, v := range filters {
		p[k] = v
	}
	return c.All(ctx, "/screener", p)
}

// Fundamentals returns a company's statements (period "annual" or "quarterly"; statement "" for all).
func (c *Client) Fundamentals(ctx context.Context, symbol, period, statement string, limit int) (Row, error) {
	return c.Get(ctx, "/fundamentals", Params{"symbol": symbol, "period": period, "statement": statement,
		"limit": limit}, true)
}

// Company returns a company's reference data and latest filings.
func (c *Client) Company(ctx context.Context, symbol string) (Row, error) {
	return c.Get(ctx, "/company", Params{"symbol": symbol}, true)
}

// Valuation returns the cash-flow (DCF) fair value, gap and verdict at the live price.
func (c *Client) Valuation(ctx context.Context, symbol string) (Row, error) {
	return c.Get(ctx, "/valuation", Params{"symbol": symbol}, true)
}

// FreeLatest returns delayed prices from the free tier (no key needed).
func (c *Client) FreeLatest(ctx context.Context, symbols []string) ([]Row, error) {
	r, err := c.Get(ctx, "/free/prices/latest", Params{"symbols": symbols}, false)
	if err != nil {
		return nil, err
	}
	return rows(r["data"]), nil
}
