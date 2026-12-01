# Báo cáo tham khảo cá nhân — Lab 17

> Bản tổng hợp do ChatGPT/Codex (OpenAI) hỗ trợ theo yêu cầu học viên. Đây là tài liệu để học viên đọc, kiểm chứng và tự viết lại theo RULES.md, không phải xác nhận học viên tự viết toàn bộ nội dung hoặc đã hoàn tất việc nộp bài.

## 1. Thông tin và môi trường

- Họ tên theo tên repo: Pham Tuan Anh.
- MSSV: 2A202603503.
- Khóa: K5; lớp cụ thể chưa được học viên cung cấp.
- Email: chưa được học viên xác nhận cho báo cáo.
- Repo: https://github.com/phamtuananhhatay/K5-L3L4-Track2-Day17-PhamTuanAnh-2A202603503-GPU-Platform
- Ngày Day17 theo lịch lớp: chưa được xác nhận. Timestamp phép đo ngày 01/12/2026 GMT+7 không tự xác định deadline.
- S1: Google Colab Tesla T4, Linux, Python 3.13.16, PyTorch 2.14.1+cu130; nguồn là số đo GPU của học viên, không dùng fixture.
- S2: Windows 10, Python 3.11.9; spawn và local IO đạt. Xem [GPU env](../../results/env.json), [local env](../../results/local.json).

## 2. Cách làm và kết quả

### S1 — GPU

Đo baseline và profile trước khi thử tăng workers, batch train và batch inference. Baseline train 776.52 ảnh/s, infer 1816.74 ảnh/s. Tag export workers2_train64_infer64 có train 1851.21 ảnh/s, infer 2658.44 ảnh/s, p95 tính mỗi batch 14.63 ms, cold start 0.2831 s. Cả ba lượt thử đạt agreement và guard loss của grader.

Nguồn: [STACK](../../submission/s1/STACK.md), [OPTIMISE](../../submission/s1/OPTIMISE.md), [s1.json](../../results/s1.json), [raw baseline](../../results/s1/bench_baseline.json), [workers2](../../results/s1/bench_workers2.json), [batch train 64](../../results/s1/bench_workers2_batch64.json), [batch train/infer 64](../../results/s1/bench_workers2_train64_infer64.json), [profile baseline](../../results/s1/profile_baseline_summary.json), [profile workers2](../../results/s1/profile_workers2_summary.json).

Một thay đổi không giúp inference trong lượt đo là workers 0→2: chờ dữ liệu giảm nhưng inference 1816.74→1775.11 ảnh/s. Phân tích đầy đủ nằm trong OPTIMISE. Lịch sử Colab: baseline 00d7b31, workers2 73e3aa4, cuối ca37524; hai lượt batch 64 chung commit cuối, không có snapshot commit riêng cho cấu hình train 64/infer 16.

### S2 — Song song, shard, autoscale

[Dự đoán](../../submission/s2/predictions.yaml) được commit ở 573d0a6 trước matrix; tuy nhiên chín số vẫn 0.0, nên dự đoán định lượng chưa hoàn chỉnh và không được sửa hồi tố. [FINDINGS](../../submission/s2/FINDINGS.md) giải thích giới hạn này.

Matrix đủ 12/12 ô. Spawn chạy thành công sau sửa pickle và main guard. Scaling W1 nhanh nhất ở 4 process trong lượt đo, fit Amdahl s≈0.2506 chỉ là tham số hiệu dụng. Shard 6000 kiện đúng một lần, không mất/trùng, imbalance≈1.0253.

Policy queue trên seed 1409: p95 wait 3 s, worker-seconds 545, cost 601; CPU: 127 s, 210, cost 21308.4. Queue dùng nhiều worker hơn nhưng giảm phạt chờ; vẫn chưa đạt hoàn toàn wait SLO 2 s.

Bằng chứng: [matrix](../../results/s2/matrix.json), [scaling](../../results/s2/scale_w1_processes.json), [shard](../../results/s2/shard.json), [CPU](../../results/s2/autoscale_cpu_sim.json), [queue](../../results/s2/autoscale_queue_sim.json), [export S2](../../results/s2.json). Code executors/spawn ở commit 96014ec, shard ở ff38943. Bộ tự chấm đã chạy lại spawn và policy replay; chưa chạy autoscale live.

### S3 — Thiết kế tham khảo

Chọn phân loại ảnh kiện hàng để tái sử dụng số đo S1. Tải 5000 rps peak, trung bình 1250 rps, SLO 200 ms đều là giả định. CPU có 8 replica peak, GPU có 6 T4 peak và 2 min; thiết kế còn cần đo end-to-end trên ứng dụng thật. Giá 0.50 USD/GPU-giờ là giả định minh họa, không phải báo giá.

Tám câu hỏi được trình bày tại [DESIGN.md](../../submission/s3/DESIGN.md); số máy đọc tại [design.yaml](../../submission/s3/design.yaml). Manifest: [API](../../submission/s3/manifests/01-api.yaml), [inference](../../submission/s3/manifests/02-inference.yaml), [autoscale](../../submission/s3/manifests/03-autoscale.yaml), [reliability](../../submission/s3/manifests/04-reliability.yaml).

Image và các endpoint serving trong manifest là contract thiết kế chưa được triển khai; checker parse đạt không đồng nghĩa có cluster chạy thật hoặc đạt SLO.

## 3. Khó khăn và quyết định kỹ thuật

GPU local ban đầu thiếu môi trường; chuyển S1 sang Colab T4 và lưu env cùng raw benchmark. Đổi runtime làm mất thư mục /content, cần clone lại trước khi đo. Dữ liệu tải một lần và được chuẩn bị trước baseline.

ProcessPool dùng lambda gây lỗi pickle; thay bằng hàm workload cấp module. Pool top-level trong demo gây vấn đề import lại dưới spawn; thêm main guard. Shard theo kho gây lệch và hash chuỗi không thống nhất giữa process; dùng toàn bộ mã kiện và SHA256.

Một con số cần giải thích khi vấn đáp là 2658.44 ảnh/s: đo trên vòng inference của lab, batch 64, không phải throughput production bảo đảm. Nếu tăng batch hoặc đổi phần cứng, phải đo lại. Cold start 0.2831 s chỉ bao gồm các phần timer lab đo, chưa gồm cấp node và tải image của Kubernetes.

## 4. Tự kiểm và giới hạn

- status: 14/14 mục hiện diện.
- s3 check: 19/19 kiểm tra nhất quán.
- grade: 63/67 điểm script ước tính: S1 21/25, S2 30/30, S3 12/12. Ngưỡng GPU còn tạm thời, chưa hiệu chuẩn chính thức.
- TA còn chấm 33 điểm nội dung và vấn đáp; không suy ra tổng điểm chính thức từ kết quả script.
- Chưa làm bonus, chưa deploy Kubernetes, chưa đo SLO production.
- Thiếu dự đoán định lượng S2 ban đầu; lịch sử S1 gộp hai lượt batch 64; các giới hạn được giữ nguyên, không chỉnh số đo/lịch sử để che thiếu sót.
- Các bản phân tích và thiết kế có AI hỗ trợ, cần học viên kiểm chứng và tự viết lại trước khi nộp. Thông tin lớp, email, ngày học và deadline phải do học viên xác nhận.

## 5. Nguồn và khai báo AI

ChatGPT/Codex (OpenAI) hỗ trợ giải thích lỗi, gợi ý thử nghiệm S1, viết bản sửa S2, chạy mô phỏng/kiểm tra và soạn tài liệu tham khảo. Học viên trực tiếp chạy S1 trên Colab và phần lớn phép đo S2 đầu tiên trên laptop. Không có số đo GPU mới do AI tạo. Các giả định S3 được ghi rõ, không nhận là số đo.

Nguồn số liệu chính là các JSON và code lab được dẫn ở trên. Nguồn ngoài: tài liệu NVIDIA/PyTorch trong STACK và OPTIMISE; tài liệu Kubernetes/KEDA trong DESIGN. Các link này là nguồn của bản tham khảo, không xác nhận học viên đã đọc toàn bộ.
