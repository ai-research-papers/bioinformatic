# Chương 1: Quá trình Nhân đôi DNA Bắt đầu ở Đâu trong Hệ gen? — Tóm tắt Siêu tốc (3–5 phút)

> **Nguồn:** *Bioinformatics Algorithms: An Active Learning Approach (Vol. I)* — Chương 1 (*Where in the Genome Does DNA Replication Begin?*)

---

## 1. Ý cốt lõi nhất (Core Takeaways)

- **Bài toán sinh học gốc:** Trước khi phân chia, tế bào phải nhân đôi hệ gen tại một vùng khởi đầu sao chép gọi là **`oriC`** (ở vi khuẩn dài khoảng ~500 nucleotide, nằm trên nhiễm sắc thể vòng đơn). Định vị `oriC` đặc biệt quan trọng trong liệu pháp gen (*gene therapy* dùng *viral vector*) để không làm hỏng khả năng tự nhân đôi của vector.
- **Tín hiệu ẩn (*DnaA box*):** Protein **DnaA** bám vào các đoạn ngắn thường dài **9 nucleotide** (*9-mer*) gọi là **DnaA box** lặp lại nhiều lần bên trong `oriC` để khởi phát nhân đôi.
- **Bước 1 — Đếm *k-mer* thường gặp (`Frequent Words`):** Trong `oriC` của *Vibrio cholerae* (hệ gen dài 1.108.250 nt), 9-mer `ATGATCAAG` xuất hiện **3 lần** (xác suất ngẫu nhiên để tồn tại một 9-mer lặp $\ge 3$ lần trong chuỗi 500 nt chỉ khoảng **1/1300**).
- **Bước 2 — Tính đến mạch bổ sung đảo ngược (`Reverse Complement`):** Hai mạch DNA chạy ngược chiều ($5' \to 3'$ đối song) và protein DnaA không phân biệt mạch nào. Trong *V. cholerae*, `ATGATCAAG` và bổ sung đảo ngược `CTTGATCAT` xuất hiện tổng cộng **6 lần** trong `oriC` và **không tạo cụm** ở bất kỳ nơi nào khác trong hệ gen (17 vị trí toàn hệ gen, nhưng chỉ tụ lại tại `151913, 152013, 152394`).
- **Bước 3 — *DnaA box* khác nhau giữa các loài → Bài toán tìm cụm (`Clump Finding`):** Trong *Thermotoga petrophila*, `ATGATCAAG` không hề xuất hiện; *DnaA box* giả thuyết là `CCTACCACC` / `GGTGGTAGG` (5 lần). Khi tổng quát hóa thành tìm mọi $(L, t)$-clump với $L = 500, t = 3$ trên *E. coli*, lại xuất hiện **hàng trăm 9-mer khác nhau** → cần thêm thông tin sinh học để khoanh vùng `oriC` trước.
- **Bước 4 — Bất đối xứng nhân đôi + Khử amin (*Deamination*) → Biểu đồ Skew:**
  - DNA polymerase chỉ đi theo **1 chiều duy nhất** ($3' \to 5'$ trên mạch khuôn, tổng hợp mạch mới $5' \to 3'$).
  - **Nửa mạch ngược (*reverse / leading half-strand*):** nhân đôi liên tục từ `oriC` → `terC` ⇒ ở trạng thái mạch kép phần lớn thời gian.
  - **Nửa mạch xuôi (*forward / lagging half-strand*):** nhân đôi gián đoạn ngược về `oriC` qua từng đoạn **Okazaki** (~2.000 nt, cần nhiều primer và **DNA ligase** nối lại) ⇒ tồn tại ở trạng thái **mạch đơn** lâu hơn nhiều.
  - Tốc độ **khử amin ($C \to T$)** trên mạch đơn cao gấp **100 lần** so với mạch kép ⇒ nửa mạch xuôi bị **thiếu hụt $C$** ($G - C$ tăng), nửa mạch ngược bị **thiếu hụt $G$** ($G - C$ giảm, do cặp lệch $T\text{-}G$ sửa thành $T\text{-}A$ ở vòng sau).
  - Do đó, khi đi dọc hệ gen theo chiều $5' \to 3'$, **`SKEW_i(Genome) = #G - #C` đạt cực tiểu (`Minimum Skew`) đúng tại ranh giới chuyển từ nửa mạch ngược sang nửa mạch xuôi — chính là vị trí gần `oriC`!** Trên *E. coli*, cực đại tại `1550413` (gần `terC`) và cực tiểu tại **`3923620`** (chỉ cách `oriC` thực nghiệm **37 nucleotide**).
- **Bước 5 — Cho phép đột biến điểm (`Hamming Distance` & `Mismatches`):** Cửa sổ 500 nt quanh `3923620` của *E. coli* không có 9-mer nào lặp $\ge 3$ lần chính xác! Nhưng DnaA vẫn bám được vào các biến thể sai khác $d = 1$ nucleotide (như *V. cholerae* có thêm `ATGATCAAC`, `CATGATCAT` → tổng 8 lần). Khi chạy **Frequent Words with Mismatches ($d=1$) and Reverse Complements**, ta tìm trúng *DnaA box* thực nghiệm của *E. coli*: **`TTATCCACA` / `TGTGGATAA`** (4 lần).
- **Giới hạn thực tế & Bài toán mở:** Dự đoán tin sinh học vẫn có thể trả về nhiều ứng viên 9-mer cùng tần suất; `terC` không phải lúc nào cũng đối diện `oriC`; đảo đoạn (*reversal*) hoặc chuyển gen ngang (*horizontal gene transfer*) làm méo đồ thị Skew; vi khuẩn có thể có nhiều `oriC` (*Wigglesworthia glossinidia*), cổ khuẩn (*Sulfolobus solfataricus* có 3 `oriC`), và nấm men *Saccharomyces cerevisiae* có ~400 `oriC` (mẫu **ACS** 11–17 nt).

---

## 2. Từ khóa quan trọng (Key Terms)

| Thuật ngữ | Giải thích ngắn gọn |
|---|---|
| **`oriC` / `terC`** | Vùng khởi đầu sao chép (*origin of replication*) và vùng kết thúc sao chép (*terminus of replication*). |
| **DnaA box** | Đoạn DNA ngắn (~9 nt) nằm trong `oriC` nơi protein DnaA bám vào để khởi phát nhân đôi. |
| ***k*-mer** | Chuỗi con DNA có độ dài $k$. |
| **Reverse Complement ($\overline{\text{Pattern}}$)** | Chuỗi thu được bằng cách lấy bazơ bổ sung ($A \leftrightarrow T, C \leftrightarrow G$) rồi đảo ngược thứ tự (do tính đối song $5' \to 3'$). |
| **$(L, t)$-Clump** | *k*-mer xuất hiện ít nhất $t$ lần bên trong một cửa sổ độ dài $L$ của hệ gen. |
| **Reverse / Forward Half-Strand** | Nửa mạch ngược (mạch dẫn đầu / *leading*, $3' \to 5'$ từ `oriC` → `terC`) và nửa mạch xuôi (mạch ra chậm / *lagging*, $5' \to 3'$ từ `oriC` → `terC`). |
| **Okazaki fragments & DNA ligase** | Các đoạn ngắn (~2.000 nt) tổng hợp gián đoạn trên nửa mạch xuôi và enzyme nối các đoạn này lại. |
| **Deamination ($C \to T$)** | Phản ứng khử amin chuyển Cytosine thành Thymine, tăng tốc gấp 100 lần trên DNA mạch đơn. |
| **$\text{SKEW}_i(\text{Genome})$** | Hiệu tích lũy $\#G - \#C$ trong $i$ nucleotide đầu tiên ($\text{SKEW}_0 = 0$; gặp $G \to +1$, gặp $C \to -1$). |
| **Hamming Distance** | Số vị trí sai khác (*mismatch*) giữa hai chuỗi cùng độ dài. |
| **$d$-Neighborhood (`NEIGHBORS`)** | Tập tất cả các *k*-mer có khoảng cách Hamming $\le d$ so với `Pattern`. |
| **Frequency Array** | Mảng kích thước $4^k$ đánh chỉ số các *k*-mer theo thứ tự từ điển qua `PATTERNTONUMBER` / `NUMBERTOPATTERN` (hệ cơ số 4: $A=0, C=1, G=2, T=3$). |
| **Overlapping Words Paradox** | Các *k*-mer khác nhau có xác suất xuất hiện khác nhau trong chuỗi ngẫu nhiên vì khả năng tự chồng lấp (ví dụ `"01"` vs `"11"`). |
| **Meselson–Stahl Experiment** | Thí nghiệm đồng vị $^{15}\text{N}/^{14}\text{N}$ (1958) chứng minh DNA nhân đôi theo cơ chế **bán bảo toàn** (*semiconservative*). |

---

## 3. Bảng so sánh nhanh (Quick Reference)

### A. So sánh 3 hệ gen vi khuẩn trong Chương 1

| Vi khuẩn | *DnaA box* & Bổ sung đảo ngược | Số lần trong `oriC` | Đặc điểm Skew / Ghi chú |
|---|---|---|---|
| ***Vibrio cholerae*** | `ATGATCAAG` / `CTTGATCAT` | **6** chính xác (**8** với $d=1$: thêm `ATGATCAAC`, `CATGATCAT`) | Hệ gen 1.108.250 nt; tạo $(500, 3)$-clump duy nhất tại vị trí `151913, 152013, 152394`. |
| ***Thermotoga petrophila*** | `CCTACCACC` / `GGTGGTAGG` | **5** chính xác | Vi khuẩn ưa nhiệt ($>80^\circ\text{C}$); Skew phức tạp (cực tiểu tại `787199`), chưa xác chứng thực nghiệm `oriC`. |
| ***Escherichia coli*** | `TTATCCACA` / `TGTGGATAA` | **0** cụm $\ge 3$ chính xác; **4** lần với $d=1$ + rev. comp. | Skew cực đại tại `1550413`, cực tiểu tại **`3923620`** (`oriC` thực nghiệm bắt đầu sau 37 nt). |

### B. So sánh Nửa mạch Ngược vs. Nửa mạch Xuôi

| Đặc tính | Reverse Half-Strand (Leading) | Forward Half-Strand (Lagging) |
|---|---|---|
| Chiều từ `oriC` $\to$ `terC` | $3' \to 5'$ | $5' \to 3'$ |
| Cách DNA polymerase sao chép | Liên tục từ `oriC` đến `terC` (chỉ cần 1 primer) | Gián đoạn ngược về `oriC` thành các đoạn Okazaki (~2.000 nt, cần nhiều primer + DNA ligase) |
| Thời gian tồn tại mạch đơn | Rất ít (chủ yếu là mạch kép) | Lâu hơn nhiều → **Deamination ($C \to T$) mạnh gấp 100×** |
| Hệ quả thống kê nucleotide | Thiếu hụt **$G$** so với $C$ | Thiếu hụt **$C$** so với $G$ |
| Xu hướng đồ thị $\text{SKEW}_i$ (đi theo $5' \to 3'$) | **Giảm** (`terC` $\to$ `oriC`) | **Tăng** (`oriC` $\to$ `terC`) |

### C. Bảng tra cứu nhanh các Thuật toán & Độ phức tạp

| Thuật toán / Bài toán | Ý tưởng cốt lõi | Độ phức tạp thời gian | Khi nào dùng? |
|---|---|---|---|
| `PATTERNCOUNT(Text, Pattern)` | Cửa sổ trượt đếm khớp chính xác (có tính chồng lấp) | $O(\lvert\text{Text}\rvert \cdot k)$ | Đếm số lần xuất hiện 1 mẫu cố định. |
| `FREQUENTWORDS(Text, k)` | Gọi `PATTERNCOUNT` cho từng vị trí trong `Text` | $O(\lvert\text{Text}\rvert^2 \cdot k)$ | Chỉ dùng khi $\lvert\text{Text}\rvert$ và $k$ rất nhỏ. |
| `FASTERFREQUENTWORDS(Text, k)` | Dùng **Frequency Array** kích thước $4^k$ + `PATTERNTONUMBER` | $O(4^k + \lvert\text{Text}\rvert \cdot k)$ | $\lvert\text{Text}\rvert$ lớn nhưng $k$ nhỏ ($k \le 10$–$12$). |
| `FINDINGFREQUENTWORDSBYSORTING` | Chuyển *k*-mer sang số, sắp xếp (`SORT`), đếm chuỗi chạy dài nhất | $O(\lvert\text{Text}\rvert \cdot (k + \log\lvert\text{Text}\rvert))$ | Khi **$k$ lớn** (không cấp phát nổi mảng $4^k$). |
| `CLUMPFINDING(Genome, k, t, L)` | Tính lại toàn bộ Frequency Array trên mỗi cửa sổ dài $L$ | $O(\lvert\text{Genome}\rvert \cdot (4^k + L \cdot k))$ | Quá chậm cho hệ gen vi khuẩn ($>10^6$ nt). |
| `BETTERCLUMPFINDING` | Cửa sổ trượt cập nhật **chỉ 2 phần tử** (bỏ *k*-mer đầu, thêm *k*-mer cuối) | $O(4^k + \lvert\text{Genome}\rvert \cdot k)$ | Tìm $(L, t)$-clump trên toàn bộ hệ gen vi khuẩn (với $k$ nhỏ). |
| `Minimum Skew` | Duyệt 1 lần tính $\text{SKEW}_{i+1} = \text{SKEW}_i + \{+1\text{ if }G, -1\text{ if }C, 0\}$ | $O(\lvert\text{Genome}\rvert)$ | Bước đầu tiên để khoanh vùng ứng viên `oriC` trên toàn hệ gen. |
| `APPROXIMATEPATTERNCOUNT` | Đếm *k*-mer có `HAMMINGDISTANCE` $\le d$ | $O(\lvert\text{Text}\rvert \cdot k)$ | Đếm số lần xuất hiện xấp xỉ của 1 mẫu cố định. |
| `FREQUENTWORDSWITHMISMATCHES` | Đánh dấu mảng `CLOSE` qua `NEIGHBORS(Text(i, k), d)` thay vì duyệt hết $4^k$ | Phụ thuộc kích thước `NEIGHBORS` ($\sum_{j=0}^{d}\binom{k}{j}3^j$) | Tìm *DnaA box* có sai khác trên cửa sổ ngắn (~500 nt). |
| `FINDINGFREQUENTWORDSWITHMISMATCHESBYSORTING` | Gom mọi `NEIGHBORS` vào mảng, chuyển thành số, sắp xếp và đếm runs | Tránh mảng $4^k$; nhanh khi $k$ lớn và $d$ nhỏ | Giải Frequent Words with Mismatches tối ưu bộ nhớ khi $k$ lớn. |
