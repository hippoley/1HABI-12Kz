# SimReady Asset Atlas

本项目是本地 SimReady / Foundation 资产的静态浏览器。默认读取当前目录下的
`assets/`，生成 `asset-index.json` 后由 `asset-browser.html` 展示。

## 生成索引

```powershell
python build_asset_index.py
```

可选参数保持向后兼容：

```powershell
python build_asset_index.py --assets-root assets --output asset-index.json
```

可通过环境变量调整对外复制路径和静态资源前缀：

- `ASSET_ATLAS_COPY_ROOT`：复制到剪贴板时使用的远端路径前缀，默认 `/opt/ai/simready`
- `ASSET_ATLAS_ASSET_BASE_URL`：浏览器加载资产文件时使用的 URL 前缀，默认使用相对路径

## 物理上下文

索引会尽量为每个文件补一层 `physical_profile`，包含：

- 源文件证据：哈希、尺寸、关键元数据、摘要
- 数学模型：宽高比、帧预算、几何统计、字符/行计数等

可用能力会自动启用：

- 图片：Pillow
- 视频：ffprobe
- 3D 模型：Blender

## 本地预览

```powershell
python -m http.server 8000
```

然后访问 `http://localhost:8000/`。
