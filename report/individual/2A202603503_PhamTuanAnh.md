# Báo cáo cá nhân — Lab 17

## 1. Thông tin và môi trường

- Họ và tên: Phạm Tuấn Anh
- MSSV: 2A202603503
- Khóa / Lớp: K5 · L3A · Track2
- Email: 26ai.anhpt9@vinuni.edu.vn
- Repo: https://github.com/phamtuananhhatay/K5-L3L4-Track2-DAY17-PhamTuanAnh-2A202603503-GPU-Platform
- Ngày học Day17 theo lịch lớp: Day 17 (01/12/2026)
- S1: Google Colab Tesla T4, Linux, Python 3.13.16, PyTorch 2.14.1+cu130; nguồn là số đo GPU của học viên, không dùng fixture.
- S2: Windows 10, Python 3.11.9; spawn và local IO đạt. Xem [GPU env](../../results/env.json), [local env](../../results/local.json).

## 2. Cách làm và kết quả

### S1 — GPU

Phần S1 được chạy trên Colab. Sau khi đo baseline và profile, ba thay đổi được thử lần lượt là tăng DataLoader workers, batch train và batch inference. Baseline đạt 776.52 ảnh/s khi train và 1816.74 ảnh/s khi inference. Tag cuối workers2_train64_infer64 đạt 1851.21 ảnh/s khi train, 2658.44 ảnh/s khi inference, p95 mỗi batch 14.63 ms và cold start 0.2831 s. Cả ba lượt thử đều đạt agreement và kiểm tra loss của grader.

Nguồn: [STACK](../../submission/s1/STACK.md), [OPTIMISE](../../submission/s1/OPTIMISE.md), [s1.json](../../results/s1.json), [raw baseline](../../results/s1/bench_baseline.json), [workers2](../../results/s1/bench_workers2.json), [batch train 64](../../results/s1/bench_workers2_batch64.json), [batch train/infer 64](../../results/s1/bench_workers2_train64_infer64.json), [profile baseline](../../results/s1/profile_baseline_summary.json), [profile workers2](../../results/s1/profile_workers2_summary.json).

Một thay đổi không giúp inference trong lượt đo là workers 0→2: chờ dữ liệu giảm nhưng inference 1816.74→1775.11 ảnh/s. Phân tích đầy đủ nằm trong OPTIMISE. Lịch sử Colab: baseline 00d7b31, workers2 73e3aa4, cuối ca37524; hai lượt batch 64 chung commit cuối, không có snapshot commit riêng cho cấu hình train 64/infer 16.

### S2 — Song song, shard, autoscale

[Dự đoán](../../submission/s2/predictions.yaml) được commit ở 573d0a6 trước matrix; tuy nhiên chín số vẫn 0.0, nên dự đoán định lượng chưa hoàn chỉnh và không được sửa hồi tố. [FINDINGS](../../submission/s2/FINDINGS.md) giải thích giới hạn này.

Matrix đủ 12/12 ô. Spawn chạy thành công sau sửa pickle và main guard. Scaling W1 nhanh nhất ở 4 process trong lượt đo, fit Amdahl s≈0.2506 chỉ là tham số hiệu dụng. Shard 6000 kiện đúng một lần, không mất/trùng, imbalance≈1.0253.

Policy queue trên seed 1409: p95 wait 3 s, worker-seconds 545, cost 601; CPU: 127 s, 210, cost 21308.4. Queue dùng nhiều worker hơn nhưng giảm phạt chờ; vẫn chưa đạt hoàn toàn wait SLO 2 s.

Bằng chứng: [matrix](../../results/s2/matrix.json), [scaling](../../results/s2/scale_w1_processes.json), [shard](../../results/s2/shard.json), [CPU](../../results/s2/autoscale_cpu_sim.json), [queue](../../results/s2/autoscale_queue_sim.json), [export S2](../../results/s2.json). Code executors/spawn ở commit 96014ec, shard ở ff38943. Bộ tự chấm đã chạy lại spawn và policy replay; chưa chạy autoscale live.

### S3 — Thiết kế dịch vụ

Thiết kế dùng bài toán phân loại ảnh kiện hàng để nối tiếp số đo S1. Với giả định peak 5000 request/s và trung bình 1250 request/s, quy mô tính được là 8 replica CPU và 6 replica GPU ở peak; mỗi tầng giữ tối thiểu 2 replica. SLO 200 ms và giá 0.50 USD/GPU-giờ là giả định cho bài tính. Cần đo lại trên ứng dụng thực trước khi dùng các con số này để vận hành.

Tám câu hỏi được trình bày tại [DESIGN.md](../../submission/s3/DESIGN.md); số máy đọc tại [design.yaml](../../submission/s3/design.yaml). Manifest: [API](../../submission/s3/manifests/01-api.yaml), [inference](../../submission/s3/manifests/02-inference.yaml), [autoscale](../../submission/s3/manifests/03-autoscale.yaml), [reliability](../../submission/s3/manifests/04-reliability.yaml).

Manifest mô tả cấu hình dự kiến. Image và endpoint phục vụ model chưa được triển khai, nên kết quả checker chỉ xác nhận tính nhất quán của thiết kế.

## 3. Khó khăn và quyết định kỹ thuật

Ban đầu máy local thiếu torch/torchvision, nên S1 được chuyển sang Colab T4. Sau khi đổi runtime, thư mục /content/lab17 không còn và phải clone lại source, tạo file MSSV rồi chuẩn bị dữ liệu. Benchmark chỉ được chạy sau khi PyTorch nhận GPU và có dữ liệu.

ProcessPool dùng lambda gây lỗi pickle; thay bằng hàm workload cấp module. Pool top-level trong demo gây vấn đề import lại dưới spawn; thêm main guard. Shard theo kho gây lệch và hash chuỗi không thống nhất giữa process; dùng toàn bộ mã kiện và SHA256.

Một con số cần giải thích khi vấn đáp là 2658.44 ảnh/s: đo trên vòng inference của lab, batch 64, không phải throughput production bảo đảm. Nếu tăng batch hoặc đổi phần cứng, phải đo lại. Cold start 0.2831 s chỉ bao gồm các phần timer lab đo, chưa gồm cấp node và tải image của Kubernetes.

## 4. Tự kiểm và giới hạn

- status: 14/14 mục hiện diện.
- s3 check: 19/19 kiểm tra nhất quán.
- grade: 63/67 điểm script ước tính: S1 21/25, S2 30/30, S3 12/12. Ngưỡng GPU còn tạm thời, chưa hiệu chuẩn chính thức.
- TA còn chấm 33 điểm nội dung và vấn đáp; không suy ra tổng điểm chính thức từ kết quả script.
- Chưa làm bonus, chưa deploy Kubernetes, chưa đo SLO production.
- Thiếu dự đoán định lượng S2 ban đầu; lịch sử S1 gộp hai lượt batch 64; các giới hạn được giữ nguyên, không chỉnh số đo/lịch sử để che thiếu sót.

## 5. Nguồn và khai báo AI

ChatGPT/Codex (OpenAI) được dùng để hướng dẫn setup, gợi ý các lần thử S1, đọc kết quả, hỗ trợ sửa code S2 và soạn tài liệu. S1 cùng các phép đo matrix, spawn, scaling và shard ban đầu được chạy trực tiếp bởi học viên. Codex chạy mô phỏng policy queue, export S2, các kiểm tra tự động và hỗ trợ tính Amdahl. Kịch bản S3, giả định tải/giá, manifest và bản thảo phân tích cũng có hỗ trợ từ Codex.

Các số benchmark được giữ theo kết quả thực tế. Những dự đoán S2 còn 0.0 và phần thiếu snapshot riêng của S1 được ghi rõ ở trên. Việc có hỗ trợ AI không thay thế yêu cầu hiểu phép đo, kiểm chứng giải thích và trả lời vấn đáp.

Nguồn số liệu chính là các JSON và code lab được dẫn ở trên. Nguồn ngoài: tài liệu NVIDIA/PyTorch trong STACK và OPTIMISE; tài liệu Kubernetes/KEDA trong DESIGN.
