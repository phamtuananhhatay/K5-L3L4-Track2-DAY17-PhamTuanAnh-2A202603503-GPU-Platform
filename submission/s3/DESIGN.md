# Thiết kế tham khảo — Phân loại ảnh kiện hàng cho LogiX-VN

> ChatGPT/Codex (OpenAI) soạn bản tham khảo dựa trên số đo S1/S2. Ứng dụng hư cấu; tải, năng lực production, giá và các ngân sách latency là giả định thiết kế. Không có triển khai Kubernetes hoặc đo SLO production. Học viên cần đọc, kiểm chứng và tự viết lại theo RULES.md.

## 1. Ứng dụng và tải

Một request chứa một ảnh crop và parcel_id. Luồng xử lý: kiểm tra ảnh → chuẩn hóa → gom batch → ResNet-18 → lưu kết quả có model_version → trả nhãn cho bộ điều khiển phân loại. CIFAR-10 của lab là proxy kỹ thuật, chưa phải model được kiểm chứng trên ảnh kiện hàng thực tế.

Kịch bản tăng 100×: một trạm 50 request/s lên 100 trạm, tổng peak 5000 request/s. Giả định peak 4 giờ/ngày, các giờ còn lại 500 request/s; trung bình (4×5000+20×500)/24 = 1250 request/s, peak/avg = 4. Mục tiêu end-to-end p95 200 ms là yêu cầu đề xuất, chưa đo đạt.

## 2. Nút thắt và bằng chứng

S1 trên T4: inference 2658.44 ảnh/s, batch 64, p95 tính mỗi batch 14.63 ms, cold start 0.2831 s. Train nhanh hơn không trực tiếp làm tăng năng lực serving. Dùng 50% throughput S1 làm năng lực kế hoạch mỗi replica GPU: 1329.22 request/s; hệ số giảm là giả định để tránh tính trùng lợi ích chuẩn bị dữ liệu, batch và overhead dịch vụ. Phải benchmark lại sau khi tách tầng.

API có kiểm tra ảnh và tiền xử lý CPU; công suất 1000 request/s/replica là giả định, không lấy W1 làm benchmark trực tiếp cho ảnh. S2 cho thấy W1 processes tốt hơn threads, còn W3 threads/async khoảng 7.44×/7.22×; vì vậy dùng process cho CPU và async cho gọi dịch vụ/ghi kết quả. Cần đo bottleneck thực tế trước khi chọn số process trong mỗi pod.

S2 CPU policy p95 wait 127 s; queue policy 3 s trên cùng trace. Bằng chứng này hỗ trợ chọn queue age/depth cho worker IO, không chứng minh SLO 200 ms. Tín hiệu GPU còn cần request rate, concurrency và lịch peak để chuẩn bị trước tải.

## 3. Sizing, Little và cold start

Nguồn số có thể kiểm bằng [design.yaml](design.yaml), [S1](../../results/s1.json), [S2](../../results/s2.json).

| Tầng | X request/s/replica | Util mục tiêu | Replica peak | Replica min | W trung bình giả định | L = λW |
|---|---:|---:|---:|---:|---:|---:|
| API/preprocess | 1000, giả định | 0.7 | ceil(5000/700) = 8 | 2 | 0.020 s | 100 |
| GPU | 1329.2188, suy ra 0.5×S1 | 0.7 | ceil(5000/930.4532) = 6 | 2 | 0.025 s | 125 |

Little dùng W trung bình giả định, không dùng p95 mỗi batch làm trung bình. Ngân sách tham khảo: API 20 ms + gom batch tối đa 10 ms + tính GPU và điều phối 25 ms + lưu/truyền 20 ms, còn dư cho biến động. Không cộng p95 từng tầng để khẳng định p95 end-to-end.

Headroom λ×T_cold ở peak: 5000×0.283088381 ≈ 1415.44 request GPU; API 5000×2 = 10000 request. Đây là lượng đến trong cold interval, không phải kích thước queue an toàn cho SLO 200 ms. Production còn có tải image, tải trọng số, scheduler và cấp node; nếu cold thực tế 30 s thì lượng đến là 150000 request. Do đó cần prewarm trước peak, không dựa vào queue giữ tất cả request chờ GPU lạnh.

## 4. Kiến trúc và scale

```mermaid
flowchart LR
    Camera[Camera + parcel_id] --> API[API / preprocess Deployment]
    API --> Buffer[Bounded batch queue / deadline]
    Buffer --> GPU[GPU inference Deployment]
    GPU --> Store[Versioned result store]
    Store --> Reply[Sorting decision]
    Metrics[Prometheus: rate / queue age / depth] --> KEDA[KEDA + scheduled prewarm]
    KEDA --> GPU
```

Duy trì ít nhất hai replica mỗi tầng để có dư địa availability. Trước cửa sổ peak, tăng GPU lên 6; API scale từ 2 lên 8 theo CPU, có thể đặt lịch tương ứng sau khi đo. Queue có giới hạn, request có deadline và cơ chế backpressure; chỉ lưu idempotency key/ảnh cần thiết theo chính sách dữ liệu.

KEDA tham khảo dùng rate nhận vào để scale trước queue dài, thêm queue depth và cron giờ cao điểm. Tín hiệu CPU không đủ cho GPU/IO worker. Các ngưỡng trong manifest là giá trị thiết kế, cần tuning cùng batch timeout và đo tải.

Nếu tải đột ngột tăng 3× peak, giới hạn 6 GPU không đủ; hệ thống rate-limit, trả lỗi có retry-after hoặc chuyển lane thủ công. Không hứa vẫn đạt SLO. HPA/KEDA không tạo ra tài nguyên GPU vật lý; node pool phải có sẵn capacity. Một GPU hỏng ở peak có thể làm giảm headroom, cần node dự phòng hoặc tăng ngân sách.

## 5. GPU và chia sẻ

Chọn một T4 riêng cho mỗi replica do đã có số đo trực tiếp. Min 2 GPU, peak 6 GPU. Chưa chứng minh một GPU chia sẻ nhiều pod vẫn giữ cùng throughput/latency; không giả định time-slicing hoặc MPS đem lại cách ly tương đương dedicated. Không thiết kế MIG trên T4. Không có LLM nên không tính KV cache.

Namespace riêng có quota 6 GPU; chia sẻ giữa team bằng namespace/quota trước, chưa cần Kueue cho dịch vụ trực tuyến này. Nếu có batch training cạnh tranh GPU, có thể đưa job vào Kueue nhưng phải giữ capacity serving riêng. Giá trị quota không bảo đảm có đủ node hay chịu được mọi hỏng hóc.

## 6. Manifest tham khảo và contract serving

Có bốn file trong [manifests/](manifests/): API, inference, autoscale, reliability. Đây là tài liệu cấu hình, chưa deploy; image example.invalid phải được thay bằng image thật sau khi viết server. Không có server HTTP, model registry hay broker production được cài sẵn bởi lab.

Server GPU cần thực hiện các contract: /startupz và /readyz trả 200 chỉ sau kiểm checksum, load weights và warmup; /livez phản ánh event loop còn hoạt động. Model chưa sẵn sàng trả 503 ở readiness. Chỉ thêm probe YAML không tự cài đặt các hành vi đó. Startup cho phép tối đa 120 s trong cấu hình; con số này không phải cold start đã đo.

Cần Kubernetes, NVIDIA device plugin và driver, KEDA CRD/controller, Prometheus cùng metrics hợp lệ. Nhãn GPU và endpoint metrics phải được xác minh tại cluster thực. Kubernetes nhận GPU resource nguyên; probes phải do ứng dụng triển khai đúng. Nguồn: [GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/), [startup/readiness probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/). Spec autoscale: [KEDA ScaledObject](https://keda.sh/docs/2.21/reference/scaledobject-spec/), [Prometheus scaler](https://keda.sh/docs/2.21/scalers/prometheus/).

## 7. Failure mode

| Lỗi riêng ứng dụng | Phát hiện | Phản ứng |
|---|---|---|
| Ảnh mờ/tối, không chứa kiện | Tỷ lệ ảnh bị reject và confidence theo camera | Chụp lại, chuyển kiểm tra thủ công; theo dõi thay đổi ánh sáng |
| Gom batch làm vượt deadline | Queue age, timeout và end-to-end p95 | Giảm timeout, prewarm, rate-limit và bỏ request hết hạn thay vì trả quyết định muộn |
| Load nhầm checkpoint sau rollout | Checksum/version và canary agreement, readiness | Không nhận traffic trước warmup; rollback bản đã kiểm chứng |
| Retry gây quyết định phân loại trùng | Idempotency key theo parcel_id/camera event và model_version | Trả lại kết quả đã lưu; không áp dụng hai lần hành động vật lý |

## 8. Chi phí và phương án rẻ hơn

Giá giả định 0.50 USD/GPU-giờ để minh họa, không phải báo giá nhà cung cấp. Không bao gồm CPU, RAM, mạng, broker, lưu trữ và vận hành.

- Sàn 2 GPU chạy 24 h: 48 GPU-giờ/ngày, 24 USD/ngày.
- Trần 6 GPU chạy 24 h: 144 GPU-giờ/ngày, 72 USD/ngày.
- Lịch peak 4 h×6 + 20 h×2 và prewarm thêm 5 phút cho 4 GPU: 64.3333 GPU-giờ/ngày, 32.1667 USD/ngày.
- Số request/ngày = 1250×86400 = 108000000.
- GPU-only USD/1000 request = 32.1667 / (108000000/1000) ≈ 0.0002978395.

Hai kịch bản 48 và 144 GPU-giờ là biên chạy cả ngày; số USD/1000 request trong YAML dùng lịch 64.3333 GPU-giờ gồm prewarm từ 07:55, không dùng lẫn các kịch bản. Chưa cộng phần giữ worker thêm sau peak theo stabilization; vì vậy đây là ngân sách lịch danh định, không phải hóa đơn autoscale chính xác. Tổng chi phí thực tế phải cộng các tầng khác; nếu chỉ xử lý một nửa số request mà giữ nguyên lịch GPU, GPU cost/request tăng gấp đôi.

Phương án tiết kiệm: ngoài peak giảm min từ 2 xuống 1 GPU: 4×6 + 20×1 + (5/60)×5 = 44.4167 GPU-giờ/ngày gồm prewarm, khoảng 22.2083 USD/ngày, tiết kiệm khoảng 9.96 USD/ngày trong mô hình giá này. Đổi lại mất dự phòng GPU ngoài peak và khó giữ SLO khi lỗi hoặc tải nhảy. Cần so chi phí lane thủ công và rủi ro downtime trước khi chọn.

## Giới hạn và nguồn hỗ trợ

Thiết kế không khẳng định model CIFAR-10 đủ chất lượng vận hành, không có phép đo end-to-end hay tải production. Các phép tính sizing chỉ đúng trong giả định đã ghi; checker đạt không đồng nghĩa hệ thống thực được triển khai hoặc đạt SLO. ChatGPT/Codex chọn kịch bản và soạn nội dung tham khảo; học viên cần tự xác nhận tính phù hợp và giải thích trong vấn đáp.

