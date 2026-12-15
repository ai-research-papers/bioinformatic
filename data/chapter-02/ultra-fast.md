# Chương 2: Mẫu DNA nào Đóng vai trò Đồng hồ Phân tử? — Tóm tắt Siêu tốc (3–5 phút)

> **Nguồn:** *Bioinformatics Algorithms: An Active Learning Approach (Vol. I)* — Chương 2 (*Which DNA Patterns Play the Role of Molecular Clocks?*)

---

## 1. Ý cốt lõi nhất (Core Takeaways)

- **Bài toán sinh học gốc (Đồng hồ sinh học — *Circadian Clock*):** Hầu hết sinh vật có nhịp sinh học ~24 giờ (rối loạn gây hội chứng **DSPS**). Ở thực vật (*Arabidopsis thaliana*), ba gen chính **`LCY`**, **`CCA1`** và **`TOC1`** tạo **vòng phản hồi âm (*negative feedback loop*)** điều phối hơn 1.000 gen nhịp sinh học nhờ các **yếu tố phiên mã (*transcription factors*)** bám vào **motif điều hòa (*regulatory motif*)** trong **vùng ngược dòng (*upstream region*, dài 600–1.000 nt)** trước mỗi gen.
- **Khác biệt cốt lõi so với Chương 1:** *DnaA box* tụ thành **clump** trong một cửa sổ ngắn (~500 nt), còn *regulatory motif* xuất hiện **rải rác tối thiểu 1 lần trên nhiều vùng ngược dòng riêng biệt** của nhiều gen khác nhau và thường bị đột biến mạnh hơn nhiều (ví dụ: *evening element* `AAAATATCT` ở *A. thaliana* khá bảo tồn, 46 lần trong ~500 gen; nhưng vùng gắn **NF-κB** `TCGGGGATTTCC` ở ruồi giấm hay **CSRE** 16-mer ở nấm men lại biến dị mạnh).
- **Bài toán chuẩn đánh giá (*Subtle Motif Problem*):** Cấy một **15-mer** (`AAAAAAAAGGGGGGG`) với **4 đột biến ngẫu nhiên** vào **10 chuỗi ngẫu nhiên dài 600 nt** (score kỳ vọng = **40**). So sánh từng cặp 15-mer thất bại vì 2 bản sao có thể khác nhau tới **8 vị trí** (lẫn vào hàng nghìn cặp ngẫu nhiên).
- **Chấm điểm Motif — Từ `SCORE` đến `Entropy` & `Relative Entropy`:**
  - Chọn 1 *k*-mer từ mỗi chuỗi trong $t$ chuỗi tạo ma trận motif $t \times k$ (`Motifs`) $\to$ `COUNT(Motifs)` ($4 \times k$) $\to$ `PROFILE(Motifs)` $\to$ `CONSENSUS(Motifs)`.
  - `SCORE(Motifs)` = tổng số ký tự không phải phổ biến nhất ở mỗi cột (càng nhỏ càng bảo tồn).
  - **Entropy** $H(p) = -\sum p_i \log_2 p_i \in [0, 2]$ phân biệt tốt hơn khi một cột có 2 bazơ ngang nhau (ví dụ `6C, 4T` có entropy thấp hơn `6C, 2A, 2T`); **Motif logo** có chiều cao tỷ lệ với hàm lượng thông tin $2 - H(p)$.
  - Khi nền nucleotide bị lệch (ví dụ 85% `A`), cần **tối đa hóa Relative Entropy** ($\text{Cross-entropy} - \text{Entropy}$) để không bị `aaaa` đánh lừa.
- **Đột phá 1 — Đổi góc nhìn từ Cột sang Hàng (`Median String`):**
  - Vì $\text{SCORE}(\text{Motifs}) = d(\text{CONSENSUS}(\text{Motifs}), \text{Motifs})$, thay vì duyệt $O(n^t \cdot k \cdot t)$ tổ hợp `Motifs` (`BRUTEFORCEMOTIFSEARCH`), ta duyệt $4^k$ chuỗi ứng viên `Pattern` và chọn *k*-mer gần nhất độc lập trong từng chuỗi: **`MEDIANSTRING`** tốn $O(4^k \cdot n \cdot k \cdot t)$ — nhanh hơn hẳn khi $k$ nhỏ, nhưng vẫn quá chậm với $k = 15$ hay $k = 20$.
- **Đột phá 2 — Thuật toán Tham lam + Quy tắc Laplace (`GreedyMotifSearch + Pseudocounts`):**
  - `GREEDYMOTIFSEARCH` duyệt từng *k*-mer ở chuỗi 1 rồi xây dần `Profile` chọn **Profile-most probable *k*-mer** ở các chuỗi tiếp theo.
  - Phiên bản gốc thất bại thảm hại (score **58** trên Subtle Motif) do **các số `0` trong ma trận Profile** xóa sạch xác suất của mọi *k*-mer lệch dù chỉ 1 bazơ (**Cromwell's rule**).
  - Áp dụng **Laplace's Rule of Succession** (cộng **pseudocount `+1`** vào mọi ô của `COUNT`) lập tức hạ score xuống **41**!
- **Đột phá 3 — Thuật toán Ngẫu nhiên Monte Carlo (`RandomizedMotifSearch` & `GibbsSampler`):**
  - **`RANDOMIZEDMOTIFSEARCH`**: Khởi tạo ngẫu nhiên `Motifs`, lặp `Profile = PROFILE(Motifs)` $\to$ `Motifs = MOTIFS(Profile, Dna)` đến khi score ngừng giảm; chạy hàng nghìn/trăm nghìn lần. Hoạt động tốt vì xác suất bắt trúng ít nhất 1 motif thật tạo ra **độ chệch thống kê (*statistical bias*)** kéo ma trận Profile rời khỏi phân bố đều `0.25`.
  - **`GIBBSSAMPLER`**: Cẩn trọng hơn — mỗi bước chỉ bỏ ngẫu nhiên **1 chuỗi $i$**, xây `Profile` (có pseudocount) từ $t - 1$ chuỗi còn lại, và bốc ngẫu nhiên có trọng số (**Profile-randomly generated *k*-mer**) để thay thế. Vì chấp nhận tạm thời tăng score nên thoát khỏi **cực trị cục bộ (*local optimum*)** tốt hơn — đạt score **38** (tốt hơn cả 40 kỳ vọng!) trên Subtle Motif và score **55** cho motif **DosR** dài **20 nt** (`CGGGACCTACGTCCCTAGCC`) điều khiển trạng thái ngủ đông của vi khuẩn lao *Mycobacterium tuberculosis* khi thiếu oxy (*hypoxia*).

---

## 2. Từ khóa quan trọng (Key Terms)

| Thuật ngữ | Giải thích ngắn gọn |
|---|---|
| **Circadian Clock & DSPS** | Đồng hồ sinh học chu kỳ ~24 giờ; rối loạn gây hội chứng *delayed sleep-phase syndrome* (DSPS). |
| **Transcription Factor & Upstream Region** | Protein điều hòa bật/tắt gen bằng cách bám vào *regulatory motif* trong vùng ngược dòng dài 600–1.000 nt trước gen. |
| **Evening Element (`AAAATATCT`)** | Motif điều hòa nhịp sinh học trong ~500 gen *Arabidopsis thaliana* do Steve Kay (2000) phát hiện bằng DNA array. |
| **$(k, d)$-Motif & Subtle Motif Problem** | *k*-mer xuất hiện trong **mọi** chuỗi của `Dna` với tối đa $d$ sai khác; benchmark chuẩn là $(15, 4)$-motif trong 10 chuỗi dài 600 nt. |
| **Motif / Count / Profile / Consensus** | Ma trận $t \times k$ các *k*-mer được chọn; ma trận đếm $4 \times k$; ma trận tần suất (tổng mỗi cột = 1); chuỗi bazơ phổ biến nhất mỗi cột. |
| **Entropy & Motif Logo** | $H(p) = -\sum p_i \log_2 p_i$ đo độ bất định của cột; chiều cao cột trong *motif logo* là hàm lượng thông tin $2 - H(p)$. |
| **Median String** | *k*-mer `Pattern` tối thiểu hóa tổng khoảng cách Hamming $d(\text{Pattern}, \text{Dna}) = \sum_{i=1}^t d(\text{Pattern}, \text{Dna}_i)$. |
| **Profile-most Probable *k*-mer** | *k*-mer trong `Text` tối đa hóa $\Pr(\text{Pattern}\mid\text{Profile}) = \prod_{j=1}^k P_{\text{Pattern}[j], j}$. |
| **Cromwell's Rule & Pseudocounts (Laplace)** | Tránh gán xác suất 0/1 tuyệt đối; cộng `+1` vào mọi phần tử `COUNT(Motifs)` để không loại oan biến thể motif. |
| **Las Vegas vs. Monte Carlo** | Las Vegas luôn cho nghiệm chính xác; Monte Carlo (như `RandomizedMotifSearch`, `GibbsSampler`, Buffon's needle) cho nghiệm xấp xỉ rất nhanh nên chạy lặp nhiều lần. |
| **Profile-randomly Generated *k*-mer** | Chọn ngẫu nhiên *k*-mer thứ $i$ theo xúc xắc lệch `RANDOM(p_1, ..., p_n)` với xác suất chuẩn hóa $p_i / \sum p_j$. |
| **Local vs. Global Optimum** | Nghiệm tối ưu trong vùng lân cận nhỏ (dễ bị kẹt) so với nghiệm tối ưu trên toàn bộ không gian tìm kiếm. |
| **DosR & Hypoxia (MTB)** | Yếu tố phiên mã điều khiển 25 gen giúp vi khuẩn lao *Mycobacterium tuberculosis* ngủ đông (*sporulation*) trong môi trường thiếu oxy; motif dài 20 nt `CGGGACCTACGTCCCTAGCC`. |
| **Relative Entropy** | $\sum_j \sum_r p_{r,j}\log_2(p_{r,j}/b_r) = \text{Cross-entropy} - \text{Entropy}$; cần **tối đa hóa** khi phân bố nền $b_r$ bị lệch. |

---

## 3. Bảng so sánh nhanh (Quick Reference)

### A. So sánh toàn bộ các Thuật toán Tìm Motif trong Chương 2

| Thuật toán | Loại | Thời gian / Đặc điểm | Kết quả trên Subtle Motif ($k=15, d=4$, score gốc = 40) | Điểm mạnh / Hạn chế |
|---|---|---|---|---|
| **`MOTIFENUMERATION`** | Brute force | Quá chậm khi $k, d$ lớn | Bất khả thi thực tế | Chỉ dùng bài toán lý tưởng $(k, d)$-motif; **thất bại hoàn toàn** nếu 1 chuỗi nhiễu không chứa motif. |
| **`BRUTEFORCEMOTIFSEARCH`** | Chính xác (duyệt `Motifs`) | $O(n^t \cdot k \cdot t)$ | Bất khả thi | Bùng nổ theo số lượng chuỗi $t$ ($n^t$). |
| **`MEDIANSTRING`** | Chính xác (duyệt `Pattern`) | $O(4^k \cdot n \cdot k \cdot t)$ | Quá chậm ở $k=15$; ở $k=13$ mất **nửa ngày** → `AAAAAtAGaGGGG` (dist **29**) | Nhanh hơn hẳn khi $k$ nhỏ và $t$ lớn, nhưng bùng nổ $4^k$ khi $k \ge 15$–$20$. |
| **`GREEDYMOTIFSEARCH`** *(gốc)* | Tham lam (deterministic) | Rất nhanh ($O(n^2 \cdot k \cdot t)$) | `gtAAAtAgaGatGtG` (score **58** — rất kém) | Bị phá hỏng bởi các số **`0`** trong ma trận `Profile`. |
| **`GREEDYMOTIFSEARCH`** *(+ Laplace)* | Tham lam + Pseudocounts | Rất nhanh | `AAAAAtAgaGGGGtt` (score **41** — tốt) | Loại bỏ số `0` nhờ `+1`; nhưng vẫn phụ thuộc chọn khởi đầu ở chuỗi 1 và không cải thiện thêm khi chạy lại. |
| **`RANDOMIZEDMOTIFSEARCH`** | Monte Carlo (đổi cả $t$ chuỗi/bước) | Rất nhanh; chạy 100.000 lần | `AAAAAAAAACAGGGG` (score **43**); tìm được motif **20 nt** của DosR (score **57**) | Tìm được motif dài ($k=20$); đổi cùng lúc tất cả $t$ motif nên đôi khi làm mất motif đúng vừa bắt được. |
| **`GIBBSSAMPLER`** | Monte Carlo (đổi 1 chuỗi/bước, ngẫu nhiên có trọng số) | Chạy 2.000 lần × $N=200$ | `AAAAAAgAGGGGGGt` (score **38** — vượt trội!); DosR 20 nt đạt score **55** | Cẩn trọng, chấp nhận bước tạm tăng score để thoát *local optimum*; cần pseudocounts và chạy nhiều khởi tạo ngẫu nhiên. |

### B. So sánh 3 hàm Chấm điểm Motif

| Hàm chấm điểm | Mục tiêu tối ưu | Ưu điểm | Khi nào thất bại? |
|---|---|---|---|
| **`SCORE(Motifs)`** | **Tối thiểu hóa** (min = 0) | Đơn giản, trực quan, tương đương $d(\text{Consensus}, \text{Motifs})$. | Chấm điểm bằng nhau cho cột `(6C, 4T)` và `(6C, 2A, 2T)`. |
| **Entropy $H(P)$** | **Tối thiểu hóa** ($\in [0, 2k]$) | Phản ánh chính xác mức độ bảo tồn & vẽ **Motif logo** ($2 - H$). | Bị đánh lừa khi tần suất nền nucleotide bị lệch (ví dụ 85% `A` → ưu tiên `aaaa`). |
| **Relative Entropy** | **Tối đa hóa** | So sánh phân bố motif với nền $b_r$ (`GCCG` đạt `6.32` thắng `aaaa` `3.46`). | Cần ước lượng phân bố nền $b_r$ trước; vẫn khó với motif bảng chữ cái lai (`CSKWYWWATKWATYYK`). |
