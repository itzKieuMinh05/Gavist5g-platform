"""Close the bibliography step at the user's requested stopping point, offline."""
from common import *

def main():
    guard(7)
    query_file=CFG/"literature_queries.json"
    metadata_file=RESULTS/"doi_metadata.json"
    original=read(query_file)
    followup={
    "id": "q14",
    "utc": "2026-12-20 13:33:12 UTC",
    "queries": [
        "\"Video Stream Recognition Using Bitstream Shape\" Github code data availability model CNN Paulikas Chmieliauskas 60 seconds github.com",
        "\"Video Stream Recognition Using Bitstream Shape for Mobile Network QoE\" \"conv1d\" filters 60 sensors-23-02548-g005 pdf",
        "\"Video Stream Recognition Using Bitstream Shape for Mobile Network QoE\" filetype:pdf -site:nih.gov"
    ]
}
    queries=[*original,followup]
    records=read(metadata_file)
    verified=sum(r["status"]=="verified" for r in records)
    n=sum(len(q["queries"]) for q in queries)
    assert len({q["id"] for q in queries})==len(queries)
    summary=dict(scope="deferred_by_user",external_comparison=False,external_fits=0,
                 published_scores_reported=0,metadata_entries=len(records),registry_confirmations=verified,
                 searches=n,followup=followup)
    save(RESULTS/"literature_scope.json",summary)
    text=f"""# Phase 07 · Nhật ký tìm kiếm

**PARTIAL · Tạm hoãn so sánh theo yêu cầu.** Trước khi thay đổi phạm vi, đã tìm các bài giai đoạn 2022–2026 về nhận dạng ứng dụng, ưu tiên lưu lượng di động, chuỗi byte theo giây, độ trễ và cách chia theo phiên. Các bài cần payload, chuỗi gói có hướng hoặc dữ liệu người dùng không sẵn trong bảng fact sẽ cần thiết kế khác. Từ khóa và ghi chú ban đầu chỉ phục vụ sàng lọc.

Đã thực hiện {n} truy vấn theo {len(queries)} lượt. Dịch vụ đăng ký DOI xác nhận {verified}/{len(records)} bản ghi siêu dữ liệu. Những lần không truy cập được không chứng minh bài báo không tồn tại. [Nhật ký gốc](../configs/literature_queries.json), [trạng thái cuối và lượt bổ sung](../results/literature_scope.json), [phản hồi đăng ký đã rút gọn](../results/doi_metadata.json).

Chưa chạy phương pháp của bài báo nào, chưa lập bảng đối chiếu với công bố và không đưa ra kết luận SOTA. Không chấm thêm tập kiểm tra, không thay đổi quyết định chọn mô hình. Giai đoạn này độc lập với kết quả nội bộ của Phase 01–06.

## Truy vấn đã thực hiện theo UTC
"""
    for q in queries:
        text+=f'\n### {q["id"]} · {q["utc"]}\n\n'+"\n".join("- "+s for s in q["queries"])+"\n"
    text+=env_note("07",["07_literature.py"],"Tổng hợp ngoại tuyến từ các tệp đã lưu. Script 07_metadata.py đã dùng để đọc metadata công khai trước khi tạm hoãn. Không cần mạng để kiểm tra nhật ký. Không huấn luyện ở bước này.")
    log=REPORT/"search_log.md"
    write(log,text)
    finish(7,"PARTIAL",[log,query_file,metadata_file,RESULTS/"literature_scope.json"],
           dict(metadata_accounted=verified<=len(records),user_scope_honored=not summary["external_comparison"],
                no_external_runs=summary["external_fits"]==0,queries_logged=n>0),
           ["Đã tạm hoãn đối chiếu và tái lập bài báo theo yêu cầu của người dùng."])
if __name__=="__main__":
    main()
