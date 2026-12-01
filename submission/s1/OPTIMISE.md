# S1 — Phiếu ghi nhận các thử nghiệm tối ưu

> BẢN THAM KHẢO DO AI HỖ TRỢ — bảng số đo lấy từ JSON của học viên; phần diễn giải do ChatGPT/Codex (OpenAI) soạn để học viên đọc, kiểm chứng và tự viết lại. Không coi bản này là bài nộp do học viên tự viết. Không tạo lại dự đoán trước thí nghiệm hoặc nhận giả thuyết do AI gợi ý thành dự đoán độc lập của học viên.

## Bằng chứng benchmark

Đơn vị: throughput là ảnh/giây, p95 là mili giây, cold start là giây. Số trong bảng được làm tròn từ JSON gốc.

| Tag | Workers | Batch train | Batch infer | Train ảnh/s | Infer ảnh/s | p95 ms | Cold s | Loss cuối | Agreement |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0 | 16 | 16 | 776.52 | 1816.74 | 4.453 | 0.188 | 1.9426 | 100% |
| workers2 | 2 | 16 | 16 | 797.73 | 1775.11 | 9.091 | 0.819 | 1.9687 | 100% |
| workers2_batch64 | 2 | 64 | 16 | 1876.65 | 1261.47 | 11.115 | 0.251 | 1.6247 | 100% |
| workers2_train64_infer64 | 2 | 64 | 64 | 1851.21 | 2658.44 | 14.630 | 0.283 | 1.6656 | 100% |

Nguồn:

- [Baseline](../../results/s1/bench_baseline.json)
- [workers2](../../results/s1/bench_workers2.json)
- [workers2_batch64](../../results/s1/bench_workers2_batch64.json)
- [workers2_train64_infer64](../../results/s1/bench_workers2_train64_infer64.json)

## Bằng chứng profile

| Tag | Chờ dữ liệu mỗi bước, median ms | Move + compute mỗi bước, median ms |
|---|---:|---:|
| baseline | 8.216 | 21.629 |
| workers2 | 1.360 | 21.307 |

Nguồn: [profile baseline](../../results/s1/profile_baseline_summary.json), [profile workers2](../../results/s1/profile_workers2_summary.json).

## Phân tích từng thay đổi 

### 1. workers2 so với baseline

Thay đổi trong config benchmark: NUM_WORKERS từ 0 thành 2.

Quan sát có trước thay đổi: profile baseline ghi chờ dữ liệu 8.216 ms và move+compute 21.629 ms mỗi bước theo median. Như vậy có thời gian chờ dữ liệu đáng chú ý, dù phần chuyển dữ liệu và tính toán vẫn lớn hơn. Không đủ cơ sở gọi toàn bộ pipeline là data-bound.

Giả thuyết được ChatGPT/Codex gợi ý trước phép đo trong cuộc trao đổi: dùng hai worker để chuẩn bị dữ liệu có thể giảm thời gian chờ của process chính. Chưa có ghi chép dự đoán độc lập của học viên trong các file đã kiểm tra; không bổ sung dự đoán định lượng sau khi biết kết quả.

Sau thay đổi, thời gian chờ trong profile giảm 8.216 → 1.360 ms, còn move+compute gần như giữ nguyên: 21.629 → 21.307 ms. Train tăng khoảng 2.7%, từ 776.52 lên 797.73 ảnh/s. Inference giảm khoảng 2.3%, từ 1816.74 xuống 1775.11 ảnh/s; p95 tăng 4.453 → 9.091 ms và cold start tăng 0.188 → 0.819 s.

Kết quả quan sát xác nhận chờ dữ liệu trong profile giảm, nhưng không cho thấy cải thiện throughput inference. Một giả thuyết giải thích là chi phí tạo worker và giao tiếp dữ liệu làm giảm lợi ích, nhất là workload ngắn. PyTorch xác nhận num_workers dương bật nạp dữ liệu đa process và worker được tạo khi khởi tạo iterator; chưa có phép đo tách riêng overhead để chứng minh đây là nguyên nhân duy nhất. Nguồn: [PyTorch — DataLoader, multi-process loading](https://docs.pytorch.org/docs/2.15/data.html#multi-process-data-loading).

Profile của lab dùng vòng train fp32 riêng, không gọi trực tiếp train_one_epoch đã chỉnh sửa; số median này không thay thế benchmark toàn epoch và không đo riêng inference. Vì vậy không quy đổi mức giảm chờ dữ liệu thành speed-up tổng thể bằng cách cộng hai median.

Commit trong bundle Colab: 73e3aa4 — S1: measure two data workers. Mốc baseline: 00d7b31 — S1: baseline and profile before optimisation.

### 2. workers2_batch64 so với workers2

Thay đổi trong config benchmark: BATCH_SIZE từ 16 thành 64; giữ workers = 2 và batch inference = 16.

Sau workers2, profile vẫn ghi phần move+compute 21.307 ms, lớn hơn thời gian chờ 1.360 ms. Giả thuyết do ChatGPT/Codex gợi ý trước lượt tiếp theo là batch train lớn hơn có thể tận dụng GPU hiệu quả hơn và giảm số bước xử lý cho cùng số ảnh. Đây chưa phải kết luận đã đo được về mức sử dụng GPU. Không có ghi chép dự đoán định lượng độc lập của học viên trong bằng chứng đã kiểm tra.

Train tăng 797.73 → 1876.65 ảnh/s, khoảng 2.35 lần so với workers2 và 2.42 lần so với baseline. Với 10000 ảnh, batch 16 cần 625 bước còn batch 64 cần 157 bước. Giảm số bước có thể giảm overhead tính trên mỗi ảnh; mức đóng góp riêng của từng nguyên nhân chưa được đo.

Loss cuối giảm 1.9687 → 1.6247 và nằm trong guard của grader. Tuy nhiên batch khác nhau làm thay đổi số cập nhật optimizer và cách chia dữ liệu; loss cuối của một epoch không chứng minh chất lượng tổng quát tốt hơn. Chưa đo accuracy trên tập kiểm tra để kết luận điều đó.

Inference giảm 1775.11 → 1261.47 ảnh/s dù batch inference vẫn là 16. Không thể kết luận chỉ batch train gây ra mức giảm; các lượt đều train lại model, điều kiện runtime có thể biến động và chưa có nhiều lần chạy độc lập để ước lượng sai số.

Kết quả của lượt này nằm trong commit ca37524 cùng lượt tiếp theo. Bundle không có commit riêng giữ pipeline ở cấu hình train 64, infer 16. Raw benchmark vẫn ghi config và pipeline_sha = 18a407204a17924a, nhưng hash này không phải một snapshot code có thể tự khôi phục. Đây là giới hạn của lịch sử lưu bằng chứng; không tạo hoặc sửa lại lịch sử để giả vờ đã có commit riêng.

### 3. workers2_train64_infer64 so với workers2_batch64

Thay đổi trong config benchmark: INFER_BATCH từ 16 thành 64; giữ workers = 2 và batch train = 64.

Giả thuyết được ChatGPT/Codex gợi ý trước lượt đo là tăng batch inference có thể nâng throughput vì xử lý nhiều ảnh mỗi lần gọi model, đồng thời latency mỗi batch có thể tăng. Chưa có ghi chép dự đoán độc lập của học viên trong file được cung cấp.

Inference tăng 1261.47 → 2658.44 ảnh/s, khoảng 2.11 lần so với lượt trước và 1.46 lần so với baseline. p95 tăng 11.115 → 14.630 ms; cold start tăng 0.251 → 0.283 s. Train dao động nhẹ 1876.65 → 1851.21 ảnh/s, không phải bằng chứng cải thiện train do thay batch inference.

Theo [run_infer trong bench.py](../../lab/s1/bench.py), dữ liệu được lấy và chuyển lên GPU trước mốc bắt đầu tính latency. Timer bao quanh infer_step và đồng bộ GPU để đo thời gian thực thi. Vì vậy p95 là latency tính inference mỗi batch, không gồm toàn bộ chờ DataLoader, thời gian gom batch trong dịch vụ, chờ hàng đợi, mạng hoặc cold start. Throughput lại đo trên vòng lặp inference đầy đủ, nên không tính được đơn giản bằng batch/p95.

Với dịch vụ có SLO, batch 64 là ứng viên tốt khi ưu tiên throughput và tải đủ lớn. Không được lấy p95/batch để suy ra p95 request. Ở tải thấp, đợi đủ 64 ảnh có thể làm request chậm; cần đo end-to-end, đặt timeout gom batch và kiểm tra độ trễ dưới tải thực tế. Chưa có các phép đo dịch vụ đó trong S1.

Commit giữ code cuối và benchmark hai lượt batch 64: ca37524 — S1: measure training and inference batch 64. Snapshot cuối có batch train = 64, batch infer = 64, workers = 2; không gọi đây là hai commit riêng.

## Kiểm tra tính đúng và lựa chọn export

- Theo JSON benchmark, cả bốn lượt có valid = true và agreement_ok = true.
- Cả ba lượt thử có loss_tail_mean không vượt 1.15 lần baseline.
- [Kết quả export](../../results/s1.json) dẫn tới bench_workers2_train64_infer64.json.
- [Code hiện tại](../../lab/s1/pipeline.py) có batch train = 64, batch infer = 64 và workers = 2.

Lý do tham khảo để chọn tag export: workers2_train64_infer64 có throughput inference cao nhất trong bốn lượt đã đo, 2658.44 ảnh/s, đồng thời train nhanh hơn baseline 2.38 lần. Lựa chọn này ưu tiên throughput trong phép đo lab, không khẳng định tối ưu latency dịch vụ. Baseline có p95 mỗi batch thấp hơn nhưng batch cũng nhỏ hơn. Cold start chính xác trong s1.json là khoảng 0.283 s; giữ nguyên số này làm đầu vào S2/S3.

Thay đổi không giúp ích cho mục tiêu inference trong lượt đo: tăng NUM_WORKERS từ 0 lên 2 làm throughput giảm 1816.74 → 1775.11 ảnh/s, trong khi p95 và cold start tăng. Nó có ích cho thời gian chờ dữ liệu trong profile train nhưng chưa có lợi cho mọi chỉ số. Đây là kết luận giới hạn trong số đo hiện có; muốn kết luận ổn định cần nhiều lượt lặp.

Agreement 100% chỉ xác nhận dự đoán của đường inference đang thử khớp tham chiếu fp32 dùng cùng trọng số của từng lượt. Nó không có nghĩa accuracy trên nhãn thật đạt 100% và không có nghĩa model sau mọi lượt train đều dự đoán giống baseline. Loss guard là kiểm tra riêng trong grader, không thay thế đánh giá accuracy.

## Nguồn cho phần giải thích tham khảo

- [Benchmark và cách đo của bài lab](../../lab/s1/bench.py): vị trí timer, profile, tham chiếu agreement và loss cuối.
- [Grader S1](../../grader/evaluate.py): guard loss không vượt 1.15 lần baseline và cách kiểm validity/agreement.
- [Pipeline](../../lab/s1/pipeline.py): các cấu hình, DataLoader và vòng train/inference.
- [PyTorch DataLoader](https://docs.pytorch.org/docs/2.15/data.html#multi-process-data-loading): cơ chế worker. Đây là tài liệu tham khảo 2.15; môi trường đo lưu PyTorch 2.14.1+cu130, không giả định hai phiên bản hoàn toàn giống nhau.
- Lịch sử commit đọc từ lab17-history.bundle ở root và được nhập vào nhánh colab-s1 trên laptop; lịch sử được giữ cùng thay đổi tổng hợp để đối chiếu code theo từng mốc.

## Công cụ hỗ trợ và giới hạn bằng chứng

ChatGPT/Codex (OpenAI) 
