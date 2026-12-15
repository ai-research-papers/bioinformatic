# Chương 1: Quá trình Nhân đôi DNA Bắt đầu ở Đâu trong Hệ gen? — Tóm tắt Trọng tâm (Fast-Track 15 phút)

> **Nguồn:** *Bioinformatics Algorithms: An Active Learning Approach (Vol. I)* — Chương 1
> **Mục tiêu:** Nắm vững trọn vẹn chuỗi tư duy từ bài toán sinh học (*tìm `oriC` và `DnaA box`*) đến hệ thống thuật toán tối ưu (Frequency Array, Sliding Window, Minimum Skew, Hamming Distance, $d$-Neighborhood, Sorting) kèm đầy đủ mã giả, bảng dữ liệu gốc, sơ đồ tư duy và cây quyết định.

---

## 1. Sơ đồ luồng tư duy của Chương 1 (Thought-Flow Diagram)

```mermaid
flowchart TD
    A["Bài toán sinh học: Tìm oriC trong hệ gen"] --> B["Quan sát V. cholerae (500 nt oriC): Tìm từ ẩn (Hidden Message)"]
    B --> C["Đếm tần suất k-mer: Frequent Words (k = 9)"]
    C --> D["Phát hiện 4 ứng viên 9-mer lặp 3 lần (P ~ 1/1300)"]
    D --> E["Bổ sung tính đối song DNA: Reverse Complement"]
    E --> F["ATGATCAAG + CTTGATCAT xuất hiện 6 lần trong oriC và không tạo cụm nơi khác"]
    F --> G["Kiểm chứng trên T. petrophila: Không có ATGATCAAG!"]
    G --> H["Kết luận: Mỗi loài có DnaA box riêng -> Bài toán Clump Finding (L=500, t=3)"]
    H --> I["Thử trên E. coli: Hàng trăm 9-mer tạo (500, 3)-clump -> Bế tắc!"]
    I --> J["Đào sâu cơ chế sinh học: DNA polymerase chỉ chạy 3' -> 5' (bất đối xứng)"]
    J --> K["Forward half-strand ở dạng mạch đơn lâu -> Deamination C -> T tăng 100x"]
    K --> L["Xây dựng Skew Diagram (#G - #C): Minimum Skew định vị oriC (~3923620 ở E. coli)"]
    L --> M["Tìm 9-mer khớp chính xác trong cửa sổ 500 nt quanh 3923620 -> Không có 9-mer lặp >= 3!"]
    M --> N["Nhận xét sinh học: DnaA bám được vào hộp có sai khác (d = 1 mismatch)"]
    N --> O["Frequent Words with Mismatches & Reverse Complements (k=9, d=1)"]
    O --> P["Thành công! Tìm ra TTATCCACA / TGTGGATAA đúng oriC thực nghiệm E. coli (+37 nt)"]
```

---

## 2. Cây quyết định: Khi nào dùng thuật toán nào? (Decision Tree)

```mermaid
flowchart TD
    Start["Bắt đầu phân tích tìm vùng khởi đầu nhân đôi / motif k-mer"] --> Q1{"Đã biết vị trí cửa sổ oriC (~500 nt) chưa?"}
    Q1 -- "Chưa (chỉ có toàn bộ hệ gen)" --> Q2{"Hệ gen có biểu đồ Skew rõ hình chữ V?"}
    Q2 -- "Có (đa số vi khuẩn đơn oriC)" --> AlgSkew["1. Chạy Minimum Skew O(|Genome|) để khoanh vùng cửa sổ L=500 quanh cực tiểu"]
    Q2 -- "Không (Skew nhiễu / nhiều cực tiểu)" --> Q3{"Muốn quét cụm k-mer trên toàn hệ gen?"}
    Q3 -- "Có" --> AlgClump["Chạy BETTERCLUMPFINDING (cửa sổ trượt O(4^k + |Genome|*k)) + đối chiếu các cực tiểu cục bộ / comparative genomics"]
    Q3 -- "Không / Cổ khuẩn & Nấm men" --> AlgOpen["Cân nhắc đa oriC (Archaea) hoặc tìm mẫu ACS / kết hợp thực nghiệm"]

    AlgSkew --> Q4
    Q1 -- "Rồi (đã có chuỗi Text ngắn)" --> Q4{"Cần cho phép sai khác (d > 0 mismatches)?"}

    Q4 -- "Không (d = 0, khớp chính xác)" --> Q5{"Giá trị k có nhỏ (k <= 10-12)?"}
    Q5 -- "Có (mảng 4^k vừa RAM)" --> AlgFA["Dùng FASTERFREQUENTWORDS (Frequency Array: O(4^k + |Text|*k))"]
    Q5 -- "Không (k lớn, 4^k bùng nổ)" --> AlgSort["Dùng FINDINGFREQUENTWORDSBYSORTING (O(|Text|*(k + log|Text|)))"]

    Q4 -- "Có (d > 0, thực tế sinh học)" --> Q6{"Cần gộp cả Reverse Complement?"}
    Q6 -- "Có (DNA mạch kép)" --> AlgBoth["Tối đa hóa COUNT_d(Text, P) + COUNT_d(Text, P_rc) dùng NEIGHBORS(P, d)"]
    Q6 -- "Không (chỉ xét 1 mạch)" --> Q7{"k nhỏ hay k lớn?"}
    Q7 -- "k nhỏ" --> AlgMisFA["Dùng FREQUENTWORDSWITHMISMATCHES (mảng CLOSE + NEIGHBORS)"]
    Q7 -- "k lớn" --> AlgMisSort["Dùng FINDINGFREQUENTWORDSWITHMISMATCHESBYSORTING (tránh mảng 4^k)"]
```

---

## 3. Các khái niệm cốt lõi & Mô hình Sinh học – Thuật toán

### 3.1. Từ Bài toán Sinh học đến Bài toán Tính toán

1. **Nền tảng sinh học:**
   - **Vùng khởi đầu sao chép (`oriC`):** Nơi enzyme **DNA polymerase** bắt đầu nhân đôi hệ gen vi khuẩn (nhiễm sắc thể vòng đơn, `oriC` dài vài trăm nucleotide).
   - **Ứng dụng thực tiễn:** Trong liệu pháp gen (*gene therapy* — thành công lần đầu năm 1990 cứu bé gái 4 tuổi mắc SCID), các *viral vector* phải giữ nguyên `oriC` để có thể tự nhân đôi và tạo protein điều trị bên trong tế bào.
   - **DnaA box:** Đoạn ngắn (~9 nt) nằm trong `oriC` đóng vai trò "thông điệp ẩn" ra lệnh cho protein **DnaA** bám vào và khởi động sao chép.
   - Tương tự cách William Legrand giải mã mật thư trong *"The Gold-Bug"* của Edgar Allan Poe (tìm cụm ký tự `";48"` xuất hiện dày đặc nhất để suy ra từ `"THE"`), ta mô hình hóa bài toán thành tìm các ***k*-mer thường gặp nhất**.

2. **Đếm mẫu & Tìm từ thường gặp (0-based indexing):**
   - Quy ước chỉ số bắt đầu từ `0`: chuỗi `Text` dài `|Text|` có các vị trí `0 .. |Text|-1`; *k*-mer bắt đầu ở vị trí `i` ký hiệu là `Text(i, k)`, *k*-mer cuối bắt đầu tại `|Text| - k`.
   - `COUNT(Text, Pattern)` **có tính các lần xuất hiện chồng lấp** (ví dụ: `COUNT(CGATATATCCATAG, ATA) = 3`, không phải 2).

```
PATTERNCOUNT(Text, Pattern)
    count ← 0
    for i ← 0 to |Text| - |Pattern|
        if Text(i, |Pattern|) = Pattern
            count ← count + 1
    return count
```

```
FREQUENTWORDS(Text, k)
    FrequentPatterns ← an empty set
    for i ← 0 to |Text| - k
        Pattern ← the k-mer Text(i, k)
        COUNT(i) ← PATTERNCOUNT(Text, Pattern)
    maxCount ← maximum value in array COUNT
    for i ← 0 to |Text| - k
        if COUNT(i) = maxCount
            add Text(i, k) to FrequentPatterns
    remove duplicates from FrequentPatterns
    return FrequentPatterns
```

- **Độ phức tạp của `FREQUENTWORDS`:** $(|Text| - k + 1)^2 \cdot k = O(|Text|^2 \cdot k)$. Chấp nhận được khi `|Text| ≈ 500`, nhưng quá chậm cho toàn bộ hệ gen.

3. **Kết quả trên `oriC` của *Vibrio cholerae* (Figure 1.3):**

| k | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|
| count | 25 | 12 | 8 | 8 | 5 | 4 | 3 |
| k-mers | tga | atga | gatca, tgatc | tgatca | atgatca | atgatcaa | `atgatcaag`, `cttgatcat`, `tcttgatca`, `ctcttgatc` |

- Trong số 4 ứng viên 9-mer lặp 3 lần (xác suất ngẫu nhiên để xuất hiện ít nhất một 9-mer lặp $\ge 3$ lần trong 500 nt là $\approx 1/1300$), **`ATGATCAAG`** và **`CTTGATCAT`** là **bổ sung đảo ngược (*reverse complement*)** của nhau ⇒ tổng cộng **6 lần** trong `oriC`.
- Kiểm chứng bằng **Pattern Matching Problem** trên toàn bộ 1.108.250 nt của *V. cholerae*: `ATGATCAAG` xuất hiện 17 lần, nhưng chỉ tạo thành cụm tại `151913, 152013, 152394` (đúng vùng `oriC`).

4. **Mở rộng sang loài khác & Bài toán Clump Finding:**
   - Ở *Thermotoga petrophila* (ưa nhiệt $>80^\circ\text{C}$), `ATGATCAAG` không xuất hiện lần nào; Ori-Finder dự đoán *DnaA box* là **`CCTACCACC` / `GGTGGTAGG`** (5 lần trong `oriC`).
   - Định nghĩa **$(L, t)$-clump:** *k*-mer xuất hiện $\ge t$ lần trong một đoạn con dài $L$ của `Genome` (ví dụ `TGCA` tạo $(25, 3)$-clump trong `gatcagcataagggtccCTGCAATGCATGACAAGCCTGCAGTtgttttac`).
   - Thất bại khi áp dụng trực tiếp trên *E. coli*: có tới **hàng trăm 9-mer** tạo $(500, 3)$-clump trên toàn hệ gen ⇒ không thể chọn ra *DnaA box* thực sự nếu chưa khoanh vùng `oriC`.

---

### 3.2. Bất đối xứng Nhân đôi DNA, Deamination & Biểu đồ Skew

1. **Tính đơn hướng của DNA polymerase:**
   - Đường pentose có 5 nguyên tử carbon $1' \dots 5'$; mỗi mạch DNA luôn có chiều quy ước **$5' \to 3'$**, hai mạch xoắn kép chạy **đối song**.
   - DNA polymerase là enzyme **đơn hướng**, chỉ có thể trượt dọc mạch khuôn theo chiều **$3' \to 5'$** (tổng hợp mạch con theo chiều $5' \to 3'$), và cần một đoạn mồi (**primer**) để khởi đầu.
   - Từ `oriC` đến vùng kết thúc `terC` (thường nằm gần đối diện trên vòng nhiễm sắc thể) chia thành 4 nửa mạch:
     - **2 nửa mạch ngược (*reverse / leading half-strands*):** đi $3' \to 5'$ từ `oriC` $\to$ `terC` → DNA polymerase sao chép **liên tục** không nghỉ.
     - **2 nửa mạch xuôi (*forward / lagging half-strands*):** đi $5' \to 3'$ từ `oriC` $\to$ `terC` → DNA polymerase phải chờ chạc ba nhân đôi (*replication fork*) mở khoảng **~2.000 nt**, gắn primer mới rồi tổng hợp **giật lùi về phía `oriC`** tạo thành các **đoạn Okazaki**, sau đó **DNA ligase** khâu liền lại.

2. **Hệ quả đột biến — Khử amin (*Deamination*):**
   - Nửa mạch xuôi tồn tại ở trạng thái **mạch đơn** lâu hơn nhiều so với nửa mạch ngược.
   - Trên mạch đơn, tốc độ **khử amin ($C \to T$)** tăng gấp **100 lần** → tạo cặp lệch $T\text{-}G$ → ở vòng nhân đôi tiếp theo được sửa thành $T\text{-}A$ ⇒ làm **giảm $C$ trên nửa mạch xuôi** và **giảm $G$ trên nửa mạch ngược**.
   - Bảng thống kê thực nghiệm trên ***Thermotoga petrophila*** (Figure 1.10):

| | #C | #G | #A | #T |
|---|---:|---:|---:|---:|
| Entire strand | 427419 | 413241 | 491488 | 491363 |
| Reverse half-strand | 219518 | 201634 | 243963 | 246641 |
| Forward half-strand | 207901 | 211607 | 247525 | 244722 |
| Difference (Reverse − Forward) | +11617 | −9973 | −3562 | +1919 |

3. **Định nghĩa Skew & Bài toán Minimum Skew:**
   - Tuyến tính hóa nhiễm sắc thể vòng tại điểm bất kỳ thành `Genome`.
   - $\text{SKEW}_0(\text{Genome}) = 0$, và với mỗi nucleotide ở vị trí $i$:
     $$\text{SKEW}_{i+1}(\text{Genome}) = \begin{cases} \text{SKEW}_i(\text{Genome}) + 1 & \text{nếu } \text{Genome}[i] = G \\ \text{SKEW}_i(\text{Genome}) - 1 & \text{nếu } \text{Genome}[i] = C \\ \text{SKEW}_i(\text{Genome}) & \text{nếu } \text{Genome}[i] \in \{A, T\} \end{cases}$$
   - Khi duyệt theo chiều $5' \to 3'$: đi trên nửa mạch ngược (`terC` $\to$ `oriC`) thì Skew **giảm**; đi qua `oriC` sang nửa mạch xuôi (`oriC` $\to$ `terC`) thì Skew **tăng** ⇒ **điểm đạt cực tiểu (`Minimum Skew`) chỉ ra vị trí xấp xỉ của `oriC`** (bất biến với điểm cắt tuyến tính hóa vòng!).
   - Trên *E. coli*: Skew đạt cực đại tại `1550413` và **cực tiểu tại `3923620`** (`oriC` thực nghiệm bắt đầu chỉ **37 nucleotide** sau vị trí này!).

---

### 3.3. Khoảng cách Hamming & Tìm *k*-mer có sai khác (*Mismatches*)

- Quanh vị trí `3923620` của *E. coli* (cửa sổ $L = 500$), không có 9-mer nào (+ bổ sung đảo ngược) lặp $\ge 3$ lần chính xác vì DnaA chấp nhận các *DnaA box* bị đột biến nhẹ ($d = 1$).
- **Khoảng cách Hamming (`HAMMINGDISTANCE(p, q)`):** số vị trí $i$ mà $p_i \ne q_i$.
- **`COUNT_d(Text, Pattern)`:** số lần `Pattern` xuất hiện trong `Text` với tối đa $d$ sai khác (ví dụ `COUNT_1(AACAAGCATAAACATTAAAGAG, AAAAA) = 4`: `AACAA`, `ATAAA`, `AAACA`, `AAAGA` — lưu ý `AAAAA` **không cần** xuất hiện chính xác trong `Text`!).

```
APPROXIMATEPATTERNCOUNT(Text, Pattern, d)
    count ← 0
    for i ← 0 to |Text| - |Pattern|
        Pattern' ← Text(i, |Pattern|)
        if HAMMINGDISTANCE(Pattern, Pattern') ≤ d
            count ← count + 1
    return count
```

- **Frequent Words with Mismatches and Reverse Complements:** tìm mọi *k*-mer tối đa hóa tổng $\text{COUNT}_d(\text{Text}, \text{Pattern}) + \text{COUNT}_d(\text{Text}, \overline{\text{Pattern}})$.
- **Kết quả trên *E. coli* ($L=500$ từ `3923620`, $k=9, d=1$):** Tìm ra **`TTATCCACA` / `TGTGGATAA`** (4 lần: `TGTGGATAA`, `TTATACACA`, `TTTGGATAA`, `TTATCCACA`) trùng khớp *DnaA box* đã xác chứng thực nghiệm! (Cùng 5 ứng viên 9-mer khác cũng đạt 4 lần như `GGATCCTGG`, `GATCCCAGC`, `GTTATCCAC`, `AGCTGGGAT`, `CTGGGATCA` → minh họa rằng tin sinh học thu hẹp không gian ứng viên và cần phối hợp thực nghiệm hoặc *comparative genomics* như sang *Salmonella enterica*).

---

## 4. Charging Stations — Tối ưu hóa Thuật toán (Giữ nguyên Mã giả & Bảng biểu)

### 4.1. Mảng Tần suất (Frequency Array) & Hệ cơ số 4 (`PATTERNTONUMBER` / `NUMBERTOPATTERN`)

Ánh xạ $A \leftrightarrow 0, C \leftrightarrow 1, G \leftrightarrow 2, T \leftrightarrow 3$. Mọi *k*-mer theo thứ tự từ điển tương ứng 1-1 với số nguyên trong $[0, 4^k - 1]$:

$$\text{PATTERNTONUMBER}(\text{Pattern}) = 4 \cdot \text{PATTERNTONUMBER}(\text{PREFIX}(\text{Pattern})) + \text{SYMBOLTONUMBER}(\text{LASTSYMBOL}(\text{Pattern}))$$

```
PATTERNTONUMBER(Pattern)
    if Pattern contains no symbols
        return 0
    symbol ← LASTSYMBOL(Pattern)
    Prefix ← PREFIX(Pattern)
    return 4 · PATTERNTONUMBER(Prefix) + SYMBOLTONUMBER(symbol)
```

```
NUMBERTOPATTERN(index, k)
    if k = 1
        return NUMBERTOSYMBOL(index)
    prefixIndex ← QUOTIENT(index, 4)
    r ← REMAINDER(index, 4)
    symbol ← NUMBERTOSYMBOL(r)
    PrefixPattern ← NUMBERTOPATTERN(prefixIndex, k - 1)
    return concatenation of PrefixPattern with symbol
```

**Bảng ví dụ `NUMBERTOPATTERN(9904, 7) = GCGGTAA` (Figure 1.21 — đọc cột nucleotide từ dưới lên):**

| n | QUOTIENT(n, 4) | REMAINDER(n, 4) | NUMBERTOSYMBOL |
|---:|---:|---:|:---:|
| 9904 | 2476 | 0 | A |
| 2476 | 619 | 0 | A |
| 619 | 154 | 3 | T |
| 154 | 38 | 2 | G |
| 38 | 9 | 2 | G |
| 9 | 2 | 1 | C |
| 2 | 0 | 2 | G |

```
COMPUTINGFREQUENCIES(Text, k)
    for i ← 0 to 4^k - 1
        FREQUENCYARRAY(i) ← 0
    for i ← 0 to |Text| - k
        Pattern ← Text(i, k)
        j ← PATTERNTONUMBER(Pattern)
        FREQUENCYARRAY(j) ← FREQUENCYARRAY(j) + 1
    return FREQUENCYARRAY
```

```
FASTERFREQUENTWORDS(Text, k)
    FrequentPatterns ← an empty set
    FREQUENCYARRAY ← COMPUTINGFREQUENCIES(Text, k)
    maxCount ← maximal value in FREQUENCYARRAY
    for i ← 0 to 4^k - 1
        if FREQUENCYARRAY(i) = maxCount
            Pattern ← NUMBERTOPATTERN(i, k)
            add Pattern to the set FrequentPatterns
    return FrequentPatterns
```

### 4.2. Tìm Từ thường gặp bằng Sắp xếp (tránh bùng nổ $4^k$ khi $k$ lớn)

**Ví dụ `Text = AAGCAAAGGTGG`, $k = 2$ (Figure 1.22):**

| 2-mer | AA | AA | AA | AG | AG | CA | GC | GG | GG | GG | GT | TG |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SORTEDINDEX | 0 | 0 | 0 | 2 | 2 | 4 | 9 | 10 | 10 | 10 | 11 | 14 |
| COUNT | 1 | 2 | 3 | 1 | 2 | 1 | 1 | 1 | 2 | 3 | 1 | 1 |

```
FINDINGFREQUENTWORDSBYSORTING(Text, k)
    FrequentPatterns ← an empty set
    for i ← 0 to |Text| - k
        Pattern ← Text(i, k)
        INDEX(i) ← PATTERNTONUMBER(Pattern)
        COUNT(i) ← 1
    SORTEDINDEX ← SORT(INDEX)
    for i ← 1 to |Text| - k
        if SORTEDINDEX(i) = SORTEDINDEX(i - 1)
            COUNT(i) ← COUNT(i - 1) + 1
    maxCount ← maximum value in the array COUNT
    for i ← 0 to |Text| - k
        if COUNT(i) = maxCount
            Pattern ← NUMBERTOPATTERN(SORTEDINDEX(i), k)
            add Pattern to the set FrequentPatterns
    return FrequentPatterns
```

### 4.3. Tối ưu Clump Finding bằng Cửa sổ trượt (`BETTERCLUMPFINDING`)

Thay vì tính lại Frequency Array ở mỗi bước trượt tốn $O(|Genome| \cdot (4^k + L \cdot k))$, khi trượt cửa sổ sang phải 1 vị trí, chỉ có **đúng 2 phần tử thay đổi** (giảm 1 ở *k*-mer đầu cũ `AA`, tăng 1 ở *k*-mer cuối mới `GC` — Figure 1.23):

| k-mer | AA | AC | AG | AT | CA | CC | CG | CT | GA | GC | GG | GT | TA | TC | TG | TT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| INDEX | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
| frequency | **3** | 0 | 2 | 0 | 1 | 0 | 0 | 0 | 0 | **1** | 3 | 1 | 0 | 0 | 1 | 0 |
| frequency' | **2** | 0 | 2 | 0 | 1 | 0 | 0 | 0 | 0 | **2** | 3 | 1 | 0 | 0 | 1 | 0 |

```
BETTERCLUMPFINDING(Genome, k, t, L)
    FrequentPatterns ← an empty set
    for i ← 0 to 4^k - 1
        CLUMP(i) ← 0
    Text ← Genome(0, L)
    FREQUENCYARRAY ← COMPUTINGFREQUENCIES(Text, k)
    for i ← 0 to 4^k - 1
        if FREQUENCYARRAY(i) ≥ t
            CLUMP(i) ← 1
    for i ← 1 to |Genome| - L
        FirstPattern ← Genome(i - 1, k)
        index ← PATTERNTONUMBER(FirstPattern)
        FREQUENCYARRAY(index) ← FREQUENCYARRAY(index) - 1
        LastPattern ← Genome(i + L - k, k)
        index ← PATTERNTONUMBER(LastPattern)
        FREQUENCYARRAY(index) ← FREQUENCYARRAY(index) + 1
        if FREQUENCYARRAY(index) ≥ t
            CLUMP(index) ← 1
    for i ← 0 to 4^k - 1
        if CLUMP(i) = 1
            Pattern ← NUMBERTOPATTERN(i, k)
            add Pattern to the set FrequentPatterns
    return FrequentPatterns
```

### 4.4. Sinh $d$-Neighborhood (`NEIGHBORS`) & Frequent Words with Mismatches

Chỉ xét các *k*-mer thuộc $d$-neighborhood của ít nhất một *k*-mer trong `Text` (ví dụ `NEIGHBORS(ACG, 1)` gồm 10 chuỗi: `ACG, CCG, GCG, TCG, AAG, AGG, ATG, ACA, ACC, ACT`; tổng kích thước tổng quát là $\sum_{j=0}^{d}\binom{k}{j}3^j$).

```
NEIGHBORS(Pattern, d)
    if d = 0
        return {Pattern}
    if |Pattern| = 1
        return {A, C, G, T}
    Neighborhood ← an empty set
    SuffixNeighbors ← NEIGHBORS(SUFFIX(Pattern), d)
    for each string Text from SuffixNeighbors
        if HAMMINGDISTANCE(SUFFIX(Pattern), Text) < d
            for each nucleotide x
                add x · Text to Neighborhood
        else
            add FIRSTSYMBOL(Pattern) · Text to Neighborhood
    return Neighborhood
```

```
FREQUENTWORDSWITHMISMATCHES(Text, k, d)
    FrequentPatterns ← an empty set
    for i ← 0 to 4^k - 1
        CLOSE(i) ← 0
        FREQUENCYARRAY(i) ← 0
    for i ← 0 to |Text| - k
        Neighborhood ← NEIGHBORS(Text(i, k), d)
        for each Pattern from Neighborhood
            index ← PATTERNTONUMBER(Pattern)
            CLOSE(index) ← 1
    for i ← 0 to 4^k - 1
        if CLOSE(i) = 1
            Pattern ← NUMBERTOPATTERN(i, k)
            FREQUENCYARRAY(i) ← APPROXIMATEPATTERNCOUNT(Text, Pattern, d)
    maxCount ← maximal value in FREQUENCYARRAY
    for i ← 0 to 4^k - 1
        if FREQUENCYARRAY(i) = maxCount
            Pattern ← NUMBERTOPATTERN(i, k)
            add Pattern to the set FrequentPatterns
    return FrequentPatterns
```

```
FINDINGFREQUENTWORDSWITHMISMATCHESBYSORTING(Text, k, d)
    FrequentPatterns ← an empty set
    Neighborhoods ← an empty list
    for i ← 0 to |Text| - k
        add NEIGHBORS(Text(i, k), d) to Neighborhoods
    form an array NEIGHBORHOODARRAY holding all strings in Neighborhoods
    for i ← 0 to |Neighborhoods| - 1
        Pattern ← NEIGHBORHOODARRAY(i)
        INDEX(i) ← PATTERNTONUMBER(Pattern)
        COUNT(i) ← 1
    SORTEDINDEX ← SORT(INDEX)
    for i ← 0 to |Neighborhoods| - 1
        if SORTEDINDEX(i) = SORTEDINDEX(i + 1)
            COUNT(i + 1) ← COUNT(i) + 1
    maxCount ← maximum value in array COUNT
    for i ← 0 to |Neighborhoods| - 1
        if COUNT(i) = maxCount
            Pattern ← NUMBERTOPATTERN(SORTEDINDEX(i), k)
            add Pattern to FrequentPatterns
    return FrequentPatterns
```

---

## 5. Bài toán Mở (Open Problems) & Các Nhánh Phụ (Detours) Quan trọng

- **Đa `oriC` ở vi khuẩn, cổ khuẩn và sinh vật nhân thực:**
  - *Wang et al. (2011)* chèn thêm `oriC` nhân tạo cách 1 triệu nt ở *E. coli* → vẫn nhân đôi bình thường ở cả hai vị trí.
  - *Wigglesworthia glossinidia* có nhiều cực tiểu Skew cục bộ, nhưng cần loại trừ nhiễu từ **đảo đoạn (*reversal*)** và **chuyển gen ngang (*horizontal gene transfer*)**.
  - Cổ khuẩn *Sulfolobus solfataricus* đã được xác chứng có **3 `oriC`** (*Lundgren et al., 2004*); *Methanococcus jannaschii* vẫn chưa xác định rõ `oriC`.
  - Nấm men *Saccharomyces cerevisiae* có **~400 `oriC`** nhận diện qua **ARS Consensus Sequence (ACS)** giàu T (11–17 nt) gắn với *Origin Recognition Complex*; riêng *S. pombe* chỉ bám vào vùng giàu AT lỏng lẻo nên gần như bất khả thi nếu chỉ phân tích trình tự thuần túy.
- **Thí nghiệm Meselson–Stahl (1958):** Nuôi *E. coli* bão hòa đồng vị nặng $^{15}\text{N}$ rồi chuyển sang môi trường nhẹ $^{14}\text{N}$:
  - Vòng 1: **1 băng tỷ trọng trung gian duy nhất** → loại bỏ mô hình **bảo toàn** (*conservative*).
  - Vòng 2: **2 băng (50% trung gian, 50% nhẹ)** → loại bỏ mô hình **phân tán** (*dispersive*), khẳng định mô hình **bán bảo toàn** (*semiconservative*).
  - Vòng 3: **25% trung gian, 75% nhẹ** → xác nhận chắc chắn mô hình bán bảo toàn.
- **Ký hiệu Big-O & Đệ quy Tháp Hà Nội:** $f(n) = O(g(n))$ khi $f(n) \le c \cdot g(n)$ với $n$ đủ lớn; Tháp Hà Nội thỏa hệ thức $T(n) = 2T(n-1) + 1 = 2^n - 1$ (100 đĩa cần nhiều bước hơn số nguyên tử trong vũ trụ).
- **Xác suất xuất hiện mẫu & Nghịch lý Từ chồng lấp (*Overlapping Words Paradox*):**
  - Với chuỗi nhị phân dài 4: $\Pr(4, 2, \text{"01"}, 1) = 11/16$ nhưng $\Pr(4, 2, \text{"11"}, 1) = 8/16 = 1/2$; ngược lại khi $t = 2$, $\Pr(4, 2, \text{"01"}, 2) = 1/16$ nhỏ hơn $\Pr(4, 2, \text{"11"}, 2) = 3/16$.
  - Xấp xỉ bỏ qua chồng lấp: $\Pr(N, A, \text{Pattern}, t) \approx \binom{N - t(k-1)}{t} / A^{tk}$ (chính xác tương đối với `ACTAT`, sai lệch lớn với mẫu tự chồng lấp như `AAAAA`).
  - Trong trò chơi *"Best Bet for Simpletons"*, với mọi $k > 2$, Người chơi 2 luôn chọn được $B$ thắng $A$ (tính **không bắc cầu** như kéo–búa–bao), tính tỷ lệ thắng bằng đa thức tương quan $K_{A,B}(t)$ và **công thức Conway**.
