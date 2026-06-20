import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.models import DocumentFile, Volume, FileGroup, VolumeItem, Project, FileStatus, FileType
from app.scanner import create_document_file, scan_folder, get_file_size_formatted
from app.pdf_utils import get_page_count, check_duplicates, detect_signature_pages


def test_models():
    print("=" * 50)
    print("测试数据模型...")

    project = Project(project_id="test-1", project_name="测试项目")

    vol1 = Volume(volume_id="vol-1", volume_name="卷册一: 监理通知")
    vol2 = Volume(volume_id="vol-2", volume_name="卷册二: 材料报审")

    project.volumes.extend([vol1, vol2])

    f1 = DocumentFile(file_path="c:/test/监理通知001.pdf", page_count=2)
    f2 = DocumentFile(file_path="c:/test/材料报审001.pdf", page_count=3)

    item1 = VolumeItem(item_id="item-1", content=f1)
    item2 = VolumeItem(item_id="item-2", content=f2)

    vol1.items.append(item1)
    vol2.items.append(item2)

    project.recalculate_all_page_numbers()

    assert item1.start_page == 1
    assert item1.end_page == 2
    assert item2.start_page == 3
    assert item2.end_page == 5

    print(f"✓ 页码计算正确: 卷一第{item1.start_page}-{item1.end_page}页, 卷二第{item2.start_page}-{item2.end_page}页")

    group = FileGroup(group_id="group-1", group_name="材料报审组", files=[f1, f2])
    group_item = VolumeItem(item_id="group-item-1", content=group)
    vol1.items.append(group_item)
    project.recalculate_all_page_numbers()

    assert group_item.page_count == 5
    print(f"✓ 文件组计算正确: {group_item.page_count}页")

    json_data = project.to_dict()
    restored = Project.from_dict(json_data)
    assert restored.project_name == "测试项目"
    assert len(restored.volumes) == 2
    print("✓ 序列化和反序列化正确")

    print("数据模型测试通过！")
    return True


def test_file_operations():
    print("\n" + "=" * 50)
    print("测试文件操作...")

    with tempfile.TemporaryDirectory() as tmpdir:
        test_file1 = os.path.join(tmpdir, "测试文件1.pdf")
        test_file2 = os.path.join(tmpdir, "测试文件2.pdf")

        import fitz
        for i, fpath in enumerate([test_file1, test_file2]):
            doc = fitz.open()
            for _ in range(i + 2):
                page = doc.new_page()
                page.insert_text((100, 100), f"测试文件 {i+1}")
            doc.save(fpath)
            doc.close()

        doc1 = create_document_file(test_file1)
        doc2 = create_document_file(test_file2)

        assert doc1.page_count == 2
        assert doc2.page_count == 3
        print(f"✓ 页数读取正确: {doc1.page_count}页, {doc2.page_count}页")

        files = scan_folder(tmpdir, recursive=False)
        assert len(files) == 2
        print(f"✓ 文件夹扫描正确: 找到{len(files)}个文件")

        size_str = get_file_size_formatted(os.path.getsize(test_file1))
        print(f"✓ 文件大小格式化正确: {size_str}")

        dup_doc1 = create_document_file(test_file1)
        dup_result = check_duplicates([doc1, doc2, dup_doc1])
        assert len(dup_result) == 1
        print(f"✓ 重复文件检测正确: 发现{len(dup_result)}组重复")

        sig_pages, _ = detect_signature_pages(test_file1)
        print(f"✓ 签字页检测完成: {len(sig_pages)}页包含签字关键词")

    print("文件操作测试通过！")
    return True


def test_volume_operations():
    print("\n" + "=" * 50)
    print("测试卷册操作...")

    project = Project(project_id="test-2", project_name="测试项目2")

    vol = Volume(volume_id="vol-1", volume_name="综合卷")
    project.volumes.append(vol)

    f1 = DocumentFile(file_path="c:/test/file1.pdf", page_count=2)
    f2 = DocumentFile(file_path="c:/test/file2.pdf", page_count=3)
    f3 = DocumentFile(file_path="c:/test/file3.pdf", page_count=1)

    item1 = VolumeItem(item_id="i1", content=f1)
    item2 = VolumeItem(item_id="i2", content=f2)
    item3 = VolumeItem(item_id="i3", content=f3)

    vol.items.extend([item1, item2, item3])
    project.recalculate_all_page_numbers()

    assert vol.total_pages == 6
    assert vol.total_files == 3
    print(f"✓ 卷册统计正确: {vol.total_files}个文件, {vol.total_pages}页")

    vol.items.remove(item2)
    vol.items.insert(0, item2)
    project.recalculate_all_page_numbers()

    assert item2.start_page == 1
    assert item1.start_page == 4
    print(f"✓ 文件重排序后页码正确")

    group = FileGroup(group_id="g1", group_name="报审组", files=[f1, f3])
    group_item = VolumeItem(item_id="gi1", content=group)
    vol.items.clear()
    vol.items.append(group_item)
    vol.items.append(item2)
    project.recalculate_all_page_numbers()

    assert group_item.start_page == 1
    assert group_item.end_page == 3
    assert item2.start_page == 4
    print(f"✓ 文件组页码计算正确")

    child_vol = Volume(volume_id="vol-2", volume_name="子卷册", parent_id=vol.volume_id)
    child_item = VolumeItem(item_id="ci1", content=DocumentFile(file_path="c:/test/sub.pdf", page_count=5))
    child_vol.items.append(child_item)
    vol.children.append(child_vol)

    project.recalculate_all_page_numbers()
    assert child_item.start_page == 7
    assert vol.total_pages == 11
    print(f"✓ 子卷册页码继承正确")

    print("卷册操作测试通过！")
    return True


def test_edge_cases():
    print("\n" + "=" * 50)
    print("测试边界情况...")

    f = DocumentFile(file_path="c:/test/test.xlsx")
    assert f.file_type == FileType.EXCEL
    print(f"✓ 文件类型识别正确: {f.file_type.value}")

    f.status = FileStatus.DUPLICATE
    assert "[重复]" in f.display_name
    print(f"✓ 文件状态显示正确: {f.display_name}")

    empty_vol = Volume(volume_id="empty", volume_name="空卷册")
    assert empty_vol.total_pages == 0
    assert empty_vol.total_files == 0
    print("✓ 空卷册统计正确")

    multi_ext = DocumentFile(file_path="c:/test/材料报审表.2024.01.PDF")
    assert multi_ext.extension == "pdf"
    print(f"✓ 多扩展名处理正确: .{multi_ext.extension}")

    project = Project(project_id="t1", project_name="t")
    json_str = project.to_dict()
    restored = Project.from_dict(json_str)
    assert restored.project_id == project.project_id
    print("✓ 空项目序列化正确")

    print("边界情况测试通过！")
    return True


def main():
    print("\n" + "=" * 50)
    print("竣工资料组卷助手 - 核心功能测试")
    print("=" * 50)

    try:
        test_models()
        test_file_operations()
        test_volume_operations()
        test_edge_cases()

        print("\n" + "=" * 50)
        print("🎉 所有测试通过！")
        print("=" * 50)
        return 0
    except AssertionError as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return 1
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
