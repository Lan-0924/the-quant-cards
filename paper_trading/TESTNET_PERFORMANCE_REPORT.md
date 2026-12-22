# Báo cáo performance: Paper trading với lệnh thật trên Binance Futures testnet

*Phạm vi:* chỉ phần **"Real orders on the Binance testnet"**: 4 book `Alpha Pool · Equal Weight` trên
Universe20, Universe50, Universe80 và Universe100 (bản testnet). Mỗi book được xem như **một danh mục độc
lập với vốn 3.750 USDT**. Báo cáo không bao gồm các shadow book và các kịch bản phí. Mọi con số là PnL thực
tế của từng book, sau phí giao dịch thực trên testnet và funding. Thời gian dùng UTC.

---

## 1. Tóm tắt

| Chỉ tiêu | Giá trị |
|---|---|
| Cửa sổ đánh giá | 2026-11-17 10:00 → 2026-11-26 01:00 UTC (208 giờ, ~8,7 ngày) |
| Vốn mỗi book | 3.750 USDT gross |
| Book tốt nhất | Universe50: **+272,7 USDT (+7,27%)** |
| Book kém nhất | Universe100: **−469,4 USDT (−12,52%)** |
| Tổng 4 book (sau phí) | −1.070,6 USDT (−7,14% của 4 × 3.750) |
| Tổng 4 book (trước phí) | −300,2 USDT (−2,00%) |
| Phí giao dịch | 770,5 USDT cho 4 book (4,40 bps/side) |
| Thực thi | 15.415 lệnh market, 15.411 khớp (99,97%), 4 lỗi |

**Nhận định chính**

1. **Chỉ Universe50 có lãi.** Ba universe còn lại lỗ từ 11,4% đến 12,5% vốn. Kết quả không đi theo kích thước
   universe: U20, danh mục tập trung nhất, lỗ đều và ít biến động nhất.
2. **Phí là yếu tố quyết định.** Turnover khoảng 0,87 lần vốn mỗi giờ, nên phí chiếm khoảng 5% vốn mỗi book
   trong 8,7 ngày. Trước phí, tổng 4 book chỉ lỗ 2,0%. Riêng U50 lãi +467 USDT trước phí.
3. **Từ 23/11, đường PnL đi gần như thẳng** vì hệ thống gần như ngừng gửi lệnh. Nguyên nhân chính là risk guard
   drawdown (62 cycle). IP bị Binance ban vì rate limit chỉ làm mất 3 cycle. Xem mục 4. Chỉ giai đoạn
   17/11 10:00 → 21/11 20:00 (107 cycle, tất cả có giao dịch) phản ánh đúng chiến lược khi đang chạy.

---

## 2. Thiết lập

| Hạng mục | Mô tả |
|---|---|
| Sàn đặt lệnh | Binance USDⓈ-M Futures **testnet** |
| Dữ liệu tín hiệu | Klines và funding từ **mainnet public API**; trọng số được tính lại mỗi giờ |
| Danh mục | `Universe{20,50,80,100}_testnet \| Alpha Pool \| Equal Weight`, mỗi danh mục 3.750 USDT gross |
| Universe testnet | Dùng quy tắc xếp hạng của nghiên cứu, nhưng chỉ xếp các symbol testnet có niêm yết. Symbol không có trên testnet được thay bằng symbol kế tiếp theo volume. Số thành viên cuối kỳ: U20 21, U50 55, U80 85, U100 110 |
| Chu kỳ | Mỗi giờ, chạy ở phút 01. Lệnh market, one-way mode |
| Hạch toán | Mỗi book có sổ riêng: vị thế, cash, phí, funding. PnL được ghi sau mỗi cycle có gửi lệnh |
| Risk guard trước giao dịch | Không gửi lệnh khi drawdown vượt 25% từ đỉnh (`max_drawdown_frac = 0.25`), khi cycle trễ quá 20 phút, hoặc khi thiếu dữ liệu |

---

## 3. PnL dashboard của 4 universe

### 3.1 PnL tích luỹ theo từng book

![PnL dashboard 4 universe](testnet_report_assets/pnl_dashboard_4_universes.png)

*Đường liền là PnL sau phí. Đường đứt là PnL trước phí (PnL + phí). Đường chấm xám là phí tích luỹ.
Vùng xám là các cycle không gửi lệnh. Ở những đoạn đó không có điểm dữ liệu, nên đường được nối thẳng tới điểm
có giao dịch kế tiếp (xem mục 4).*

### 3.2 So sánh 4 universe trên cùng một trục (% vốn book)

![Lợi nhuận tích luỹ 4 universe](testnet_report_assets/pnl_overlay.png)

### 3.3 Drawdown

![Drawdown 4 universe](testnet_report_assets/drawdown_4_universes.png)

### 3.4 Bảng kết quả toàn cửa sổ (17/11 10:00 → 26/11 01:00)

| Universe (testnet) | PnL sau phí (USDT) | Return / vốn book | PnL trước phí (USDT) | Phí (USDT) | Funding nhận (USDT) | MaxDD | Turnover / giờ | Số vị thế cuối |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Universe20 | −428,95 | −11,44% | −231,32 | 197,63 | +2,72 | 12,90% | 0,92 | 21 |
| Universe50 | **+272,70** | **+7,27%** | +467,14 | 194,45 | −1,24 | 8,50% | 0,87 | 55 |
| Universe80 | −444,95 | −11,87% | −263,60 | 181,35 | +12,15 | 15,21% | 0,80 | 85 |
| Universe100 | −469,44 | −12,52% | −272,41 | 197,03 | +6,92 | 12,66% | 0,87 | 109 |
| **Tổng 4 book** | **−1.070,65** | **−7,14%** | −300,18 | 770,46 | +20,55 | | | |

Cách tính:

- Return là PnL chia cho 3.750 USDT.
- MaxDD tính trên đường vốn cộng dồn, đơn vị là vốn ban đầu của book.
- Turnover / giờ = notional đã giao dịch ÷ vốn ÷ số giờ.
- Funding có dấu dương khi book nhận tiền.

### 3.5 Hai giai đoạn: giao dịch đầy đủ và gần như ngừng giao dịch

| Universe | **GĐ 1**: 17/11 10:00 → 21/11 20:00 (107 cycle, tất cả có giao dịch) | Sharpe GĐ 1 (năm hoá) | Vol GĐ 1 (năm hoá) | % giờ có lãi GĐ 1 | **GĐ 2**: 21/11 21:00 → 26/11 01:00 (101 giờ, 35 cycle có giao dịch) |
|---|---:|---:|---:|---:|---:|
| Universe20 | −355,5 USDT (−9,48%) | −34,8 | 22% | 32,7% | −73,5 USDT (−1,96%) |
| Universe50 | +99,9 USDT (+2,66%) | +1,67 | 131% | 42,1% | +172,8 USDT (+4,61%) |
| Universe80 | −394,7 USDT (−10,53%) | −8,29 | 104% | 36,4% | −50,2 USDT (−1,34%) |
| Universe100 | −463,1 USDT (−12,35%) | −10,98 | 92% | 31,8% | −6,4 USDT (−0,17%) |

Sharpe và volatility tính trên lợi nhuận theo giờ của giai đoạn 1, với hệ số năm hoá 8760. Với chỉ 107 quan sát,
các con số này **chỉ có tính mô tả, không có ý nghĩa thống kê**. Giai đoạn 2 không tính Sharpe, vì có những khoảng
không có dữ liệu dài tới 32 giờ.

### 3.6 PnL theo ngày (USDT, sau phí)

| Ngày (UTC) | Universe20 | Universe50 | Universe80 | Universe100 |
|---|---:|---:|---:|---:|
| 17/11 (từ 10:00) | −70,0 | +32,2 | −15,6 | −47,5 |
| 18/11 | −48,7 | −50,5 | −67,5 | −94,3 |
| 19/11 | −63,7 | −45,9 | −120,6 | −116,5 |
| 20/11 | −47,4 | **+231,9** | +111,0 | +87,9 |
| 21/11 | −135,3 | −74,8 | −203,7 | −179,7 |
| 22/11 | −62,0 | +10,5 | −43,9 | −41,9 |
| 23/11 | −56,6 | +49,5 | −20,0 | −24,2 |
| 24/11 | +35,3 | +15,1 | −3,1 | −24,2 |
| 25/11 | +17,0 | +14,7 | −54,1 | −20,6 |
| 26/11 (đến 01:00) | +2,5 | +89,9 | −27,4 | −8,5 |

*Từ 23/11, số liệu mỗi ngày là chênh lệch giữa các điểm dữ liệu thưa (mục 4). Chúng phản ánh mark-to-market
của vị thế đang giữ, không phải kết quả giao dịch trong ngày.*

**Diễn giải theo universe**

- **Universe20:** lỗ gần như tuyến tính và ít biến động nhất (vol 22%/năm). Book này không tham gia cú tăng ngày
  20/11 mà U50/80/100 hưởng. Phí 197,6 USDT chiếm khoảng 46% khoản lỗ. Phần còn lại (−231 USDT trước phí) là
  tín hiệu sai hướng một cách nhất quán: chỉ 33% số giờ có lãi.
- **Universe50:** là book duy nhất có lãi trước và sau phí. Phần lớn lợi nhuận đến từ cú biến động ngày 20/11
  (+231,9 USDT, đỉnh +10,5% lúc 14:00) và từ giai đoạn 2 (+172,8 USDT, mark-to-market của vị thế đang giữ).
  Nếu bỏ ngày 20/11, U50 chỉ còn +40,8 USDT.
- **Universe80:** có MaxDD lớn nhất (15,2%). Book này lên +3,3% vào ngày 20/11, rồi mất 203,7 USDT trong ngày
  21/11 và tiếp tục giảm trong giai đoạn 2.
- **Universe100:** có kết quả kém nhất (−12,5%). Gần như toàn bộ khoản lỗ phát sinh ở giai đoạn 1 (−463 USDT).
  Trong giai đoạn 2, book này gần như đi ngang (−6,4 USDT).

---

## 4. Vì sao từ 23/11 đường PnL đi thẳng

**Cách dữ liệu được ghi.** PnL của mỗi book chỉ được ghi **sau một cycle có gửi lệnh**. Khi một cycle không gửi
lệnh, không có điểm mới. Biểu đồ nối thẳng điểm trước với điểm có giao dịch kế tiếp. Đoạn thẳng đó **không phải
đường PnL thật**: trong khoảng trống, vị thế vẫn được giữ nguyên và vẫn lãi lỗ theo giá. Toàn bộ biến động này
dồn vào điểm kế tiếp.

**Từ 22/11 23:00 đến 26/11 01:00 (75 giờ), chỉ 10 cycle gửi được lệnh:**

| Kết quả của cycle | Số cycle | Thời điểm |
|---|---:|---|
| Gửi lệnh bình thường (có điểm dữ liệu) | 10 | 23/11 00:00, 01:00, 05:00, 17:00; 24/11 01:00–04:00; 25/11 12:00; 26/11 01:00 |
| Bị **risk guard drawdown** chặn | 62 | Gần như toàn bộ thời gian còn lại |
| Lỗi do **IP bị Binance ban** (rate limit) | 3 | 24/11 07:00, 24/11 08:00, 25/11 23:00 |

Tính trên cả giai đoạn 2 (từ 21/11 21:00), có 63 cycle bị risk guard chặn. Cycle đầu tiên bị chặn là
21/11 21:00. Sau đó hệ thống giao dịch lại bình thường suốt ngày 22/11, rồi bị chặn liên tục từ 22/11 23:00.

**1. Nguyên nhân chính: risk guard drawdown 25%.**

- Trước mỗi cycle, hệ thống kiểm tra margin balance của tài khoản testnet. Đây là tài khoản chung dùng để
  khớp lệnh cho cả 4 book, và là điểm duy nhất mà 4 universe không độc lập với nhau.
- Nếu margin balance thấp hơn 75% đỉnh, lệnh vẫn được lập (khoảng 102–110 lệnh) nhưng không được gửi.
  Log ghi: `pre-trade check failed: margin balance … is more than 25% below peak 5,642`.
- Đỉnh là 5.642 USDT (20/11), nên ngưỡng là 4.231,7 USDT.
- Từ 22/11 23:00, margin dao động trong khoảng 4.067–4.230 USDT, ngay dưới ngưỡng. Chỉ những giờ margin
  nhích lên trên ngưỡng thì cycle mới gửi lệnh, ví dụ cycle cuối 26/11 01:00 với margin 4.258 USDT.

**2. Nguyên nhân phụ: IP bị Binance ban.**

- Ba cycle thất bại với lỗi `-1003 Way too many requests; IP banned until …`: Binance tạm chặn IP của server vì
  số request vượt giới hạn.
- Lần đầu mất hai cycle liên tiếp (24/11 07:00, 08:00), lần sau mất một cycle (25/11 23:00). Từ cycle kế tiếp,
  hệ thống chạy lại bình thường.
- Các cycle này không ghi bất kỳ dữ liệu nào. Chúng chỉ kéo dài thêm các khoảng trống vốn đã có do risk guard.

**3. Hệ thống dừng sau cycle 26/11 01:00.** Không có dữ liệu sau thời điểm này.

**Hệ quả cho việc đánh giá.**

- Trong phần lớn giai đoạn 2, các book **không tái cân bằng theo tín hiệu**. Chúng chỉ giữ vị thế cũ.
- PnL giai đoạn này (U20 −73,5, U50 +172,8, U80 −50,2, U100 −6,4 USDT) là PnL của vị thế bị "đóng băng",
  không phải hiệu quả của chiến lược.
- Riêng U50 tăng +89,9 USDT ở đoạn cuối (25/11 12:00 → 26/11 01:00). Đây cũng là mark-to-market dồn lại sau 13 giờ
  không có dữ liệu.

---

## 5. Chất lượng thực thi

| Chỉ tiêu | Giá trị |
|---|---|
| Lệnh gửi / khớp / lỗi | 15.415 / 15.411 / 4 |
| Lệnh lỗi | `-2027 Exceeded the maximum allowable position at current leverage` (METUSDT, XPLUSDT lúc 17/11 10:00) và `-4028 Leverage 10 is not valid` (cùng hai mã lúc 17/11 11:00) |
| Lệnh / cycle (trung vị) | 107 |
| Notional / lệnh | trung vị 64 USDT, trung bình 118 USDT, tối đa 2.453 USDT |
| Phí | 4,40 bps/side bình quân (phần lớn lệnh chịu 4 hoặc 5 bps) |
| Half-spread mainnet lúc ra quyết định | trung vị 1,35 bps (P75 2,28, P90 3,72) |
| Slippage so với mid testnet | trung vị **5,5 bps** (P25 2,0, P75 14,8, P90 24,5) |
| Symbol bị bỏ qua | 612 lần do lượng cần giao dịch < min notional, 10 lần do target < min notional, 12 lần do symbol không niêm yết trên testnet |

Order book testnet mỏng hơn mainnet rất nhiều. Vì vậy slippage testnet (trung vị 5,5 bps, đuôi P90 24,5 bps)
**không phải ước lượng chi phí thực trên mainnet**. Trên mainnet, half-spread lúc ra quyết định chỉ khoảng 1,35 bps.

---

## 6. Hạn chế

- **Cửa sổ rất ngắn:** 208 giờ, trong đó chỉ 107 giờ giao dịch đầy đủ. Kết quả chịu ảnh hưởng mạnh của một sự kiện
  (20/11) và không đủ để kết luận về khả năng sinh lời của chiến lược.
- **Giai đoạn 2 gần như không giao dịch:** xem mục 4. PnL giai đoạn này không đại diện cho chiến lược.
- **Testnet không phải thị trường thật:** giá, độ sâu sổ lệnh và funding trên testnet có thể khác mainnet.
  PnL tính bằng mark price testnet. Tiền testnet không có giá trị thật.
- **Một cycle bị thiếu chi tiết khớp:** ở cycle 20/11 08:00, sàn không trả về chi tiết của 92 lệnh đã khớp.
  Các vị thế này chỉ được giao cho các book ở cycle kế tiếp, nên khoảng +450 USDT biến động giá trong một giờ đó
  không được tính vào PnL của book nào. PnL từng book ngày 20/11 vì vậy là con số thận trọng.
