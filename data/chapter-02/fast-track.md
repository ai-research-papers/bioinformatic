# Chương 2: Mẫu DNA nào Đóng vai trò Đồng hồ Phân tử? — Tóm tắt Trọng tâm (Fast-Track 15 phút)

> **Nguồn:** *Bioinformatics Algorithms: An Active Learning Approach (Vol. I)* — Chương 2
> **Mục tiêu:** Nắm vững hành trình từ sinh học đồng hồ phân tử (*circadian clock*, *transcription factor*, *DosR* ở vi khuẩn lao) qua 5 thế hệ thuật toán tìm motif (*Implanted Motif* $\to$ *Median String* $\to$ *Greedy + Laplace* $\to$ *Randomized Motif Search* $\to$ *Gibbs Sampling*) kèm đầy đủ mã giả chuẩn, bảng dữ liệu gốc, sơ đồ tư duy Mermaid.js và cây quyết định.

---

## 1. Sơ đồ luồng tư duy của Chương 2 (Thought-Flow Diagram)

```mermaid
flowchart TD
    A["Bài toán sinh học: Tìm Regulatory Motif (VD: đồng hồ sinh học LCY/CCA1/TOC1, NF-kB, DosR)"] --> B["Mô hình 1: Implanted Motif Problem - MOTIFENUMERATION(Dna, k, d)"]
    B --> C["Hai điểm yếu: quá chậm với (15, 4) và sụp đổ nếu 1 chuỗi nhiễu không chứa motif"]
    C --> D["Mô hình 2: Chấm điểm ma trận t x k bằng SCORE(Motifs) và Entropy / Motif Logo"]
    D --> E["BRUTEFORCEMOTIFSEARCH duyệt Motifs: O(n^t * k * t) -> bất khả thi"]
    E --> F["Đổi góc nhìn cột sang hàng: SCORE(Motifs) = d(CONSENSUS, Motifs)"]
    F --> G["MEDIANSTRING duyệt Pattern: O(4^k * n * k * t) -> nhanh với k nhỏ, nhưng k=15 hay k=20 vẫn quá chậm"]
    G --> H["Thuật toán nhanh: GREEDYMOTIFSEARCH dùng Profile-most probable k-mer"]
    H --> I["Thất bại trên Subtle Motif (score 58) do xác suất 0 trong Profile!"]
    I --> J["Cromwell's Rule + Laplace's Rule of Succession (Pseudocounts +1) -> score giảm mạnh xuống 41"]
    J --> K["Chuyển sang Monte Carlo: RANDOMIZEDMOTIFSEARCH (chạy nhiều lần, bắt độ chệch thống kê)"]
    K --> L["Đổi cả t motif mỗi bước dễ làm mất motif đúng -> nâng cấp sang GIBBSSAMPLER"]
    L --> M["GIBBSSAMPLER đổi 1 motif/bước theo Profile-randomly generated k-mer (+ pseudocounts)"]
    M --> N["Thành công vượt trội: Subtle Motif score 38; DosR 20-mer (MTB) score 55"]
```

---

## 2. Cây quyết định: Khi nào dùng thuật toán tìm Motif nào? (Decision Tree)

```mermaid
flowchart TD
    Start["Cần tìm Regulatory Motif chung trên tập t vùng ngược dòng Dna"] --> Q1{"Dữ liệu có chắc chắn sạch (100% chuỗi đều chứa motif) và k, d rất nhỏ?"}
    Q1 -- "Có (bài toán lý tưởng)" --> AlgEnum["Dùng MOTIFENUMERATION(Dna, k, d) để liệt kê đủ mọi (k, d)-motif"]
    Q1 -- "Không (dữ liệu DNA array thực tế có nhiễu / k, d lớn)" --> Q2{"Độ dài motif k có nhỏ (k <= 10-12) và cần nghiệm CHÍNH XÁC?"}

    Q2 -- "Có (4^k nhỏ)" --> AlgMedian["Dùng MEDIANSTRING(Dna, k): O(4^k * n * k * t) — đảm bảo tìm đúng chuỗi trung vị tối ưu"]
    Q2 -- "Không (k >= 13-20, 4^k bùng nổ)" --> Q3{"Ưu tiên tốc độ chạy 1 lần hay chất lượng tối ưu qua nhiều lần chạy?"}

    Q3 -- "Chạy cực nhanh 1 lần (deterministic)" --> AlgGreedy["Dùng GREEDYMOTIFSEARCH CÓ Pseudocounts (+1 Laplace) — TUYỆT ĐỐI tránh bản không pseudocounts"]
    Q3 -- "Chất lượng cao nhất, sẵn sàng chạy lặp hàng nghìn lần (Monte Carlo)" --> Q4{"Cần hội tụ nhanh hay muốn thoát cực trị cục bộ tốt nhất?"}

    Q4 -- "Hội tụ nhanh, đơn giản" --> AlgRand["Dùng RANDOMIZEDMOTIFSEARCH (+ pseudocounts) chạy 1.000 - 100.000 lần"]
    Q4 -- "Tránh mất motif đúng & thoát local optimum tốt nhất" --> AlgGibbs["Dùng GIBBSSAMPLER (+ pseudocounts) đổi 1 chuỗi/bước, chạy nhiều khởi tạo ngẫu nhiên"]

    Start --> Q5{"Phân bố nền nucleotide của Dna có bị lệch mạnh (VD: 85% A)?"}
    Q5 -- "Có" --> ScoreRel["Tối đa hóa Relative Entropy (Cross-entropy - Entropy) thay vì tối thiểu hóa SCORE / Entropy"]
    Q5 -- "Không (nền cân bằng)" --> ScoreEnt["Tối thiểu hóa Entropy (thực tế) hoặc SCORE(Motifs)"]
```

---

## 3. Nền tảng Sinh học & Mô hình hóa Bài toán

### 3.1. Đồng hồ sinh học (*Circadian Clock*) & Motif điều hòa
- **Đồng hồ phân tử:** *Konopka & Benzer (1971)* phát hiện đột biến trên một gen đơn làm lệch chu kỳ nhịp sinh học của ruồi giấm (19 giờ hoặc 28 giờ thay vì ~24 giờ); ở người, trục trặc đồng hồ sinh học gây hội chứng **DSPS** (*delayed sleep-phase syndrome*).
- **Vòng phản hồi âm ở thực vật (*Arabidopsis thaliana*):** Ba gen điều hòa **`LCY`**, **`CCA1`**, **`TOC1`** tự duy trì chu kỳ ngày/đêm trong từng tế bào:
  - Buổi sáng: ánh sáng kích hoạt phiên mã `LCY` và `CCA1` $\to$ ức chế `TOC1`.
  - Buổi tối: ánh sáng giảm $\to$ `LCY` và `CCA1` giảm $\to$ `TOC1` tăng mạnh vào ban đêm và kích hoạt lại `LCY`, `CCA1`.
- **Cơ chế điều hòa biểu hiện gen:** Các protein điều hòa này là **yếu tố phiên mã (*transcription factors*)** gắn vào các đoạn DNA ngắn (**regulatory motif**) nằm trong **vùng ngược dòng (*upstream region*, dài 600–1.000 nt)** trước điểm khởi đầu phiên mã (*promoter*).
- **Ví dụ thực nghiệm:**
  - **Evening Element (`AAAATATCT`):** *Steve Kay (2000)* dùng **DNA array** (đo đồng thời 8.000 gen *A. thaliana*) lọc ra ~500 gen nhịp sinh học; `AAAATATCT` xuất hiện **46 lần** và khi gây đột biến vào motif này thì gen mất nhịp sinh học.
  - **NF-κB ở ruồi giấm (*Drosophila melanogaster*):** Điều khiển gen miễn dịch sau nhiễm khuẩn; 10 vùng gắn 12-mer có chuỗi đồng thuận `TCGGGGATTTCC` nhưng biến dị mạnh hơn nhiều (Figure 2.1).
  - **CSRE ở nấm men (*S. cerevisiae*):** Dài 16 nt nhưng chỉ có 5 vị trí bảo tồn mạnh (`1, 8, 9, 12, 13`); 11 vị trí còn lại nhận 1 trong 2 bazơ (`CSKWYWWATKWATYYK` $\to$ tương ứng $2^{11} = 2048$ motif riêng lẻ).

### 3.2. Implanted Motif Problem & Subtle Motif Problem
- Một *k*-mer gọi là **$(k, d)$-motif** nếu nó xuất hiện trong **mọi** chuỗi của tập `Dna` với tối đa $d$ sai khác.

```
MOTIFENUMERATION(Dna, k, d)
    Patterns ← an empty set
    for each k-mer Pattern in Dna
        for each k-mer Pattern' differing from Pattern by at most d mismatches
            if Pattern' appears in each string from Dna with at most d mismatches
                add Pattern' to Patterns
    remove duplicates from Patterns
    return Patterns
```

- **Subtle Motif Problem (bài toán chuẩn benchmark toàn chương):** Cấy 15-mer `AAAAAAAAGGGGGGG` đã bị đột biến ngẫu nhiên ở **4 vị trí** vào mỗi chuỗi trong **10 chuỗi ngẫu nhiên dài 600 nt**.
  - Hai bản sao đột biến của cùng 15-mer (ví dụ `AgAAgAAAGGttGGG` và `cAAtAAAAcGGGGcG`) có thể khác nhau tới **8 vị trí** $\to$ so sánh từng cặp chuỗi hoàn toàn thất bại vì có hàng nghìn cặp 15-mer ngẫu nhiên khác nhau ít hơn 8 vị trí.
  - Ngoài ra, dữ liệu **DNA array** thực tế luôn có **nhiễu** (một số gen không thực sự chứa motif) $\to$ chỉ cần 1 chuỗi thiếu motif là $(k, d)$-motif không còn tồn tại!

---

## 4. Chấm điểm Motif: SCORE, Entropy, Motif Logo & Relative Entropy

Cho $t$ chuỗi DNA độ dài $n$, chọn 1 *k*-mer từ mỗi chuỗi tạo ma trận **`Motifs`** ($t \times k$):
- **`COUNT(Motifs)`** ($4 \times k$): số lần xuất hiện của từng nucleotide `A, C, G, T` ở mỗi cột.
- **`PROFILE(Motifs)`** ($4 \times k$): chia `COUNT` cho $t$; tổng mỗi cột bằng 1.
- **`CONSENSUS(Motifs)`**: chuỗi tạo bởi nucleotide phổ biến nhất ở mỗi cột.
- **`SCORE(Motifs)`**: tổng số ký tự không phải phổ biến nhất (chữ thường) trong ma trận `Motifs`.

**Bảng Figure 2.5 — Minh họa tính `SCORE(Motifs)` theo cột vs. theo hàng (NF-κB, Score = 30):**

| | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | Hamming dist |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|---:|
| 1 | T | C | G | G | G | G | g | T | T | T | t | t | 3 |
| 2 | c | C | G | G | t | G | A | c | T | T | a | C | 4 |
| 3 | a | C | G | G | G | G | A | T | T | T | t | C | 2 |
| 4 | T | t | G | G | G | G | A | c | T | T | t | t | 4 |
| 5 | a | a | G | G | G | G | A | c | T | T | C | C | 3 |
| 6 | T | t | G | G | G | G | A | c | T | T | C | C | 2 |
| 7 | T | C | G | G | G | G | A | T | T | c | a | t | 3 |
| 8 | T | C | G | G | G | G | A | T | T | c | C | t | 2 |
| 9 | T | a | G | G | G | G | A | a | c | T | a | C | 4 |
| 10 | T | C | G | G | G | t | A | T | a | a | C | C | +3 |
| **SCORE** | 3+ | 4+ | 0+ | 0+ | 1+ | 1+ | 1+ | 5+ | 2+ | 3+ | 6+ | 4 | **= 30** |
| **CONSENSUS** | T | C | G | G | G | G | A | T | T | T | C | C | |

- **Entropy cột:** $H(p_1, \dots, p_N) = -\sum_{i=1}^N p_i \log_2 p_i$ (quy ước $0 \log_2 0 = 0$).
  - Cột 2 `(0.2, 0.6, 0, 0.2)` có $H \approx 1.371$; cột 12 `(0, 0.6, 0, 0.4)` bảo tồn hơn nên có $H \approx 0.971$; cột 5 `(0, 0, 0.9, 0.1)` có $H \approx 0.469$; bảo tồn tuyệt đối $H = 0$; đều $1/4$ đạt cực đại $H = 2$.
- **Motif Logo:** Chiều cao tổng của cột bằng **hàm lượng thông tin (*information content*)** $2 - H(p_1, \dots, p_N)$.
- **Relative Entropy (Detour):** Khi phân bố nền $b_r$ bị lệch (ví dụ $b_A=0.5, b_C=0.18, b_G=0.2, b_T=0.12$), cần **tối đa hóa**:
  $$\text{RelativeEntropy}(P) = \sum_{j=1}^k \sum_{r \in \{A,C,G,T\}} p_{r,j} \log_2 \frac{p_{r,j}}{b_r} = \text{CrossEntropy}(P) - \text{Entropy}(P)$$
  Nhờ đó motif sinh học thật `GCCG` ($9.85 - 3.53 = \mathbf{6.32}$) thắng motif giả giàu A `aaaa` ($4.18 - 0.72 = \mathbf{3.46}$).

---

## 5. Tiến hóa Các Thuật toán Tìm Motif (Giữ nguyên Mã giả & Bảng gốc)

### 5.1. Từ `BRUTEFORCEMOTIFSEARCH` sang `MEDIANSTRING`

- Quan sát vàng (Figure 2.5): cộng theo cột bằng cộng theo hàng $\implies \text{SCORE}(\text{Motifs}) = d(\text{CONSENSUS}(\text{Motifs}), \text{Motifs})$.
- Do đó tìm `Motifs` tối thiểu hóa `SCORE` tương đương tìm chuỗi trung vị **`Pattern`** tối thiểu hóa $d(\text{Pattern}, \text{Dna}) = \sum_{i=1}^t d(\text{Pattern}, \text{Dna}_i)$, trong đó $d(\text{Pattern}, \text{Text}) = \min_{\text{Pattern}' \in \text{Text}} \text{HAMMINGDISTANCE}(\text{Pattern}, \text{Pattern}')$.
- Rút độ phức tạp từ $O(n^t \cdot k \cdot t)$ xuống **$O(4^k \cdot n \cdot k \cdot t)$**.

```
DISTANCEBETWEENPATTERNANDSTRINGS(Pattern, Dna)
    k ← |Pattern|
    distance ← 0
    for each string Text in Dna
        HammingDistance ← ∞
        for each k-mer Pattern' in Text
            if HammingDistance > HAMMINGDISTANCE(Pattern, Pattern')
                HammingDistance ← HAMMINGDISTANCE(Pattern, Pattern')
        distance ← distance + HammingDistance
    return distance
```

```
MEDIANSTRING(Dna, k)
    distance ← ∞
    for i ← 0 to 4^k - 1
        Pattern ← NUMBERTOPATTERN(i, k)
        if distance > DISTANCEBETWEENPATTERNANDSTRINGS(Pattern, Dna)
            distance ← DISTANCEBETWEENPATTERNANDSTRINGS(Pattern, Dna)
            Median ← Pattern
    return Median
```

### 5.2. `GREEDYMOTIFSEARCH` & Quy tắc kế tiếp Laplace (Pseudocounts)

- Xác suất một ma trận `Profile` sinh ra chuỗi `Pattern`: $\Pr(\text{Pattern} \mid \text{Profile}) = \prod_{j=1}^k P_{\text{Pattern}[j], j}$ (ví dụ NF-κB: $\Pr(\text{ACGGGGATTACC}\mid\text{Profile}) = 0.000839808 < \Pr(\text{TCGGGGATTTCC}\mid\text{Profile}) = 0.0205753$).
- **Profile-most probable *k*-mer:** *k*-mer trong `Text` có $\Pr(\text{Pattern} \mid \text{Profile})$ lớn nhất (hòa thì lấy *k*-mer xuất hiện đầu tiên).

```
GREEDYMOTIFSEARCH(Dna, k, t)
    BestMotifs ← motif matrix formed by first k-mers in each string from Dna
    for each k-mer Motif in the first string from Dna
        Motif1 ← Motif
        for i = 2 to t
            apply Laplace's Rule of Succession to form Profile from motifs Motif1, ..., Motifi-1
            Motifi ← Profile-most probable k-mer in the i-th string in Dna
        Motifs ← (Motif1, ..., Motift)
        if SCORE(Motifs) < SCORE(BestMotifs)
            BestMotifs ← Motifs
    return BestMotifs
```

- **Tại sao bắt buộc phải có Pseudocounts (+1)?** Theo **Cromwell's rule**, nếu một ô trong `Profile` bằng `0`, mọi chuỗi lệch ở vị trí đó lập tức nhận xác suất bằng `0` (ví dụ `TCGTGGATTTCC` lệch đúng 1 vị trí bị chấm `0` ngang hàng với `AAATCTTGGAA`). Áp dụng **Laplace's Rule of Succession** (cộng `1` vào mọi phần tử `COUNT(Motifs)`, mẫu số tăng từ $m$ lên $m + 4$) kéo điểm trên Subtle Motif từ **58** xuống **41**!

### 5.3. `RANDOMIZEDMOTIFSEARCH` (Monte Carlo)

- Khởi tạo ngẫu nhiên `Motifs` từ $t$ chuỗi, lặp `Profile ← PROFILE(Motifs)` (kèm pseudocounts) và `Motifs ← MOTIFS(Profile, Dna)` đến khi `SCORE(Motifs)` không còn giảm nữa (chắc chắn dừng vì `SCORE` là số nguyên không âm giảm chặt!).

```
RANDOMIZEDMOTIFSEARCH(Dna, k, t)
    randomly select k-mers Motifs = (Motif1, ..., Motift) in each string from Dna
    BestMotifs ← Motifs
    while forever
        Profile ← PROFILE(Motifs)
        Motifs ← MOTIFS(Profile, Dna)
        if SCORE(Motifs) < SCORE(BestMotifs)
            BestMotifs ← Motifs
        else
            return BestMotifs
```

- **Vì sao khởi đầu ngẫu nhiên lại hội tụ được?** Chỉ cần một lần chạy tình cờ bắt trúng $\ge 1$ motif thật (xác suất tuy nhỏ nhưng khi chạy lặp 1.000–100.000 lần sẽ gần như chắc chắn xảy ra), ma trận `Profile` sẽ lệch khỏi phân bố đều `0.25` và kéo các chuỗi còn lại về đúng motif thật!
- Trên Subtle Motif (100.000 lần chạy): trả về `AAAAAAAAACAGGGG` (score **43**, Figure 2.7).

### 5.4. `GIBBSSAMPLER` (Monte Carlo cẩn trọng)

- Khác với `RANDOMIZEDMOTIFSEARCH` thay đổi cùng lúc cả $t$ chuỗi (dễ vứt mất motif đúng) và chỉ đi xuống theo score, **`GIBBSSAMPLER`** mỗi bước chỉ rút **1 chuỗi ngẫu nhiên $i$**, xây `Profile` (có pseudocounts) từ $t - 1$ chuỗi còn lại, rồi chọn thay thế bằng **Profile-randomly generated *k*-mer** dùng xúc xắc lệch `RANDOM(p_1, ..., p_n)` (chuẩn hóa $p_j / \sum p$).
- Vì cho phép tạm thời bước sang cấu hình có score cao hơn, `GIBBSSAMPLER` dễ thoát khỏi **cực trị cục bộ (*local optimum*)** hơn.

```
GIBBSSAMPLER(Dna, k, t, N)
    randomly select k-mers Motifs = (Motif1, ..., Motift) in each string from Dna
    BestMotifs ← Motifs
    for j ← 1 to N
        i ← RANDOM(t)
        Profile ← profile matrix formed from all strings in Motifs except for Motifi
        Motifi ← Profile-randomly generated k-mer in the i-th sequence
        if SCORE(Motifs) < SCORE(BestMotifs)
            BestMotifs ← Motifs
    return BestMotifs
```

- Trên Subtle Motif (2.000 lần chạy × $N = 200$): trả về `AAAAAAgAGGGGGGt` với score **38** (thậm chí thấp hơn cả score kỳ vọng 40 của mẫu cấy!).

---

## 6. Nghiên cứu Tình huống Thực tế: Lao Tiềm ẩn (DosR trong *Mycobacterium tuberculosis*)

- Vi khuẩn lao **MTB** gây $>1$ triệu ca tử vong/năm và khoảng **1/3 dân số thế giới** mang thể tiềm ẩn (*latent TB* — ngủ đông/*sporulation* trong điều kiện thiếu oxy **hypoxia** để né kháng sinh).
- Yếu tố phiên mã **DosR** điều hòa 25 gen đáp ứng thiếu oxy. Phân tích tập con 10 gen × 250 nt cho thấy sự bổ trợ giữa các thuật toán:

| k | MEDIANSTRING Consensus | Score | RANDOMIZEDMOTIFSEARCH Consensus | Score |
|---:|---|---:|---|---:|
| 8 | `CATCGGCC` | 11 | `CCGACGGG` | 13 |
| 9 | `GGCGGGGAC` | 16 | `CCATCGGCC` | 16 |
| 10 | `GGTGGCCACC` | 19 | `CCATCGGCCC` | 21 |
| 11 | `GGACTTCCGGC` | 20 | `ACCTTCGGCCC` | 25 |
| 12 | `GGACTTCCGGCC` | 23 | `GGACCAACGGCC` | 28 |

- Với $k = 20$ (quá lớn cho `MEDIANSTRING`), **`RANDOMIZEDMOTIFSEARCH`** tìm ra **`CGGGACCTACGTCCCTAGCC`** (score **57** — chứa trọn cả 12-mer `GGACTTCCGGCC` và `GGACCAACGGCC` với vài sai khác nhỏ), và **`GIBBSSAMPLER`** (2.000 lần × $N=200$) tìm ra cùng chuỗi đồng thuận 20 nt này nhưng với tập motif tốt hơn đạt score **55**!

---

## 7. Các Nhánh Phụ (Detours) Quan trọng

- **Gene Expression & DNA Arrays:** Thông tin chảy `DNA -> RNA (transcription) -> Protein (translation)`; điều hòa phiên mã tại *promoter* là điểm kiểm soát hiệu quả nhất. **DNA array** gắn hàng triệu *probe* lên chip thủy tinh/silicon; *target* gắn huỳnh quang bám vào *probe* bổ sung tạo tín hiệu mạnh tỷ lệ thuận mức biểu hiện gen (thí nghiệm tìm *evening element* đo 8.000 gen cùng lúc).
- **Buffon's Needle & Thuật toán Monte Carlo đầu tiên (1812):** Khi thả ngẫu nhiên cây kim dài bằng khoảng cách giữa các ván sàn ($= 2$), xác suất kim cắt vạch là $\Pr(\text{loss}) = \frac{1}{2}\int_{-1}^{1}\frac{2\arccos(1-x)}{\pi}\,dx = \frac{2}{\pi}$. Laplace nhận ra có thể thả kim hàng nghìn lần lấy xác suất thực nghiệm $P_e$ để xấp xỉ $\pi \approx \frac{2}{P_e}$ — khai sinh thuật toán **Monte Carlo** đầu tiên trong lịch sử!
