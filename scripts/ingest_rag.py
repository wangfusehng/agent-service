"""将所有在售产品的保险条款导入 RAG 知识库。"""

import asyncio
import sys
from pathlib import Path
from dotenv import load_dotenv

# 支持从项目根目录直接运行 python scripts/ingest_rag.py。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from langchain_community.embeddings import DashScopeEmbeddings
from langchain_milvus import BM25BuiltInFunction, Milvus

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.infra.database import AsyncSessionFactory, close_database
from app.modules.product.service import ProductService
from app.rag.pipeline import RAGPipeline

logger = get_logger(__name__)


async def main() -> None:
    pipeline = None
    try:
        embedding_model = DashScopeEmbeddings(model="text-embedding-v4")
        vector_store = Milvus(
            embedding_function=embedding_model,
            collection_name="insurance_collection",
            builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
            vector_field=["dense", "sparse"],
            connection_args={"uri": settings.rag.milvus_url},
            auto_id=True,
        )
        pipeline = RAGPipeline(vector_store)

        async with AsyncSessionFactory() as session:
            products = await ProductService(session).list_products()

        logger.info("查询到在售产品", count=len(products))
        for index, product in enumerate(products, start=1):
            logger.info("开始导入产品", index=index, total=len(products), product_id=product.id)
            try:
                await pipeline.ingest(product)
            except Exception:
                logger.exception("产品导入失败", product_id=product.id)
                raise
            logger.info("产品导入完成", index=index, total=len(products), product_id=product.id)
        logger.info("RAG 知识库导入完成", count=len(products))
    finally:
        if pipeline is not None:
            pipeline.close()
        await close_database()


if __name__ == "__main__":
    configure_logging(settings.logging.level)
    asyncio.run(main())
