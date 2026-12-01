# S2 — Kết quả và phân tích tham khảo

> Bản tham khảo do ChatGPT/Codex (OpenAI) hỗ trợ theo yêu cầu học viên. Số liệu lấy từ các file kết quả thực tế; phần diễn giải cần được học viên kiểm chứng và tự viết lại theo RULES.md. Không sửa dự đoán sau khi đo.

## 1. Dự đoán và matrix

Dự đoán được commit tại 573d0a6 trước matrix. Tuy nhiên cả chín số speed-up trong [predictions.yaml](predictions.yaml) vẫn là 0.0, tức còn giá trị mẫu, không phải dự đoán định lượng có ý nghĩa. Ba lý do có tham khảo gợi ý ChatGPT/Codex. Không bổ sung số dự đoán hồi tố. Đây là thiếu sót nội dung dù grader kiểm thời điểm lưu vẫn đạt.

Nguồn đo: [matrix.json](../../results/s2/matrix.json), n = 8. Mỗi speed-up = thời gian tuần tự / thời gian chế độ đang xét.

| Workload | Dự đoán threads/processes/async đã lưu | Threads đo | Processes đo | Async đo |
|---|---|---:|---:|---:|
| W1 Python thuần | 0.0 / 0.0 / 0.0 | 0.92× | 1.62× | 0.95× |
| W2 SHA256 | 0.0 / 0.0 / 0.0 | 7.36× | 1.63× | 1.01× |
| W3 IO | 0.0 / 0.0 / 0.0 | 7.44× | 4.39× | 7.22× |

W1 giữ GIL trong code Python nên threads không tăng tốc ở phép đo này. Processes dùng các interpreter riêng, có thể chạy trên nhiều core nhưng startup và giao tiếp làm speed-up thấp hơn 8×.

W2 gọi hashlib xử lý khối 1 MiB qua mã C có thể nhả GIL. Threads đạt 7.36×; processes chỉ 1.63× vì phép đo bao gồm startup process và overhead. Không kết luận mọi thư viện C đều nhả GIL.

W3 chủ yếu chờ server, nên threads và async chồng lấp thời gian chờ. Async dùng semaphore giới hạn 8 lời gọi và gather giữ thứ tự kết quả. Với W1/W2, harness chạy hàm đồng bộ ngay trong event loop nên async gần như tuần tự; không nhầm với async dùng executor.

Các cơ chế workload/harness được mô tả trực tiếp trong [workloads.py](../../lab/s2/workloads.py) và [measure.py](../../lab/s2/measure.py). Mỗi bảng hiện dựa trên một lượt đo, không có khoảng tin cậy.

## 2. Lỗi spawn, pickle và bản sửa

Ban đầu runner process dùng lambda cục bộ, không pickle được dưới spawn. [executors.py](../../lab/s2/executors.py) đã gửi trực tiếp hàm workload cấp module qua submit; lấy kết quả theo thứ tự future đã tạo. Pool dùng context spawn.

[demo_spawn.py](../../lab/s2/demo_spawn.py) cần main guard để process con import module không tạo pool đệ quy. Lệnh s2 spawn đã chạy thành công; matrix sau sửa đủ 12/12 ô. Code executors và dữ liệu scaling được lưu ở commit 96014ec. [Matrix lỗi ban đầu](../../results/s2/matrix_before_fixes.json) được giữ riêng.

## 3. Scaling và Amdahl

Nguồn: [scale_w1_processes.json](../../results/s2/scale_w1_processes.json).

| Process n | Thời gian s | S(n), mốc 1 process | S(n)/n |
|---:|---:|---:|---:|
| 1 | 3.1814 | 1.000 | 100.0% |
| 2 | 1.6748 | 1.900 | 95.0% |
| 4 | 1.1679 | 2.724 | 68.1% |
| 8 | 1.2145 | 2.620 | 32.7% |

Fit S(n) = 1 / (s + (1-s)/n) bằng cách tìm s trong [0,1] với bước 0.0001, tối thiểu tổng bình phương sai số trên bốn điểm, cho s ≈ 0.2506. Mốc ở đây là runner 1 process, khác mốc sequential của matrix.

s là tỷ lệ tuần tự hiệu dụng theo mô hình fit, không phải phép đo trực tiếp rằng 25.06% mã nguồn bắt buộc chạy tuần tự. Mô hình Amdahl đơn giản không biểu diễn startup, tranh chấp tài nguyên và biến động runtime. Nó dự báo đường tăng đơn điệu, trong khi kết quả 8 process hơi chậm hơn 4; fit vì vậy chỉ xấp xỉ. 4 process nhanh nhất trong lượt scaling này; không tự sửa n_workers đã dùng trong dự đoán matrix.

## 4. Shard

Dùng toàn bộ mã kiện làm khóa thay cho tên kho; thay hash chuỗi Python bằng SHA256 để mọi process tính cùng shard. Hai thay đổi xử lý hai vấn đề riêng: phân bố lệch và hash không ổn định giữa process.

[Trước sửa](../../results/s2/shard_before_fixes.json): xử lý đúng một lần 619, trùng 2761, mất 2620, imbalance 2.2533×.
[Sau sửa](../../results/s2/shard.json): xử lý đúng một lần 6000, trùng 0, mất 0; các worker nhận 1513, 1485, 1464, 1538 kiện. Imbalance = 1538 / (6000/4) ≈ 1.0253×, đạt ngưỡng 1.25.

Đây là bảo đảm phân vùng của tập dữ liệu kiểm tra, không đồng nghĩa đã có exactly-once khi worker crash/retry trong hệ thống thực tế; dịch vụ cần idempotency hoặc cơ chế xác nhận phù hợp.

## 5. Autoscale CPU và queue

Hai lượt dùng cùng seed 1409 và cold start từ S1: 0.283088381 giây. Nguồn: [CPU](../../results/s2/autoscale_cpu_sim.json), [queue](../../results/s2/autoscale_queue_sim.json).

| Chỉ số | CPU | Queue |
|---|---:|---:|
| p95 wait (s) | 127 | 3 |
| Worker-seconds | 210 | 545 |
| Late task-seconds vượt SLO 2 s | 105492 | 280 |
| Cost = worker-seconds + 0.2 × late task-seconds | 21308.4 | 601.0 |
| Số task được phục vụ | 1666 | 1666 |

Queue giảm chi phí mục tiêu khoảng 97.2% dù dùng nhiều worker-seconds hơn. Không diễn giải cost mô phỏng thành USD. Queue p95 3 s vẫn vượt SLO wait 2 s; policy tốt hơn CPU nhưng chưa đáp ứng hoàn toàn SLO.

CPU thấp vì worker chủ yếu chờ IO, nên policy CPU không thấy đủ áp lực để scale. Queue dùng waiting, tốc độ tăng backlog, capacity và cold_s để ước lượng nhu cầu. Target trả về là tổng worker; starting được tính trong current để tránh yêu cầu lặp. Khi queue rỗng, policy giữ worker ít nhất max(10 s, cold_s), sau đó giảm từng worker; cách này có thể giữ dư tài nguyên khi tải đã hạ.

Grader công khai đã replay các seed 11/12/13 với cold start 10/40 s và cho 8/8 điểm policy. Không có bằng chứng về seed ẩn, môi trường production hoặc multi-region. Số worker và đường tải không bị hard-code theo seed 1409.

## 6. Trạng thái

[results/s2.json](../../results/s2.json) đã export đủ matrix, scaling, shard và hai policy. Kiểm tra script S2 công khai đạt 30/30 tại lượt chạy này, nhưng TA vẫn có thể đánh giá thiếu sót dự đoán và nội dung giải thích. Chưa chạy autoscale --live; core yêu cầu mô phỏng đã có.

ChatGPT/Codex hỗ trợ sửa executors, demo_spawn, shard, policy_queue, chạy mô phỏng, tính fit và soạn bản tham khảo; học viên đã trực tiếp chạy matrix, spawn, scale và shard trước đó.

