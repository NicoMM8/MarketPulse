"""
Patrón Repositorio para la entidad Article.
Encapsula las operaciones de acceso a datos, garantizando inserciones
idempotentes y evitando la duplicación de noticias mediante content_hash y url.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.schemas.article import ArticleCreate


_SPANISH_STOPWORDS = frozenset({
    "que", "los", "las", "una", "uno", "unos", "unas", "con", "por", "para",
    "del", "sobre", "entre", "como", "cual", "esta", "este", "esto", "estan",
    "son", "han", "hay", "hoy", "mas", "sin", "sus", "tras", "ante", "bajo",
})


class ArticleRepository:
    """Gestor de operaciones de persistencia para noticias financieras."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, article_id: int) -> Optional[Article]:
        """Obtiene un artículo por su clave primaria."""
        stmt = select(Article).where(Article.id == article_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_hash(self, content_hash: str) -> Optional[Article]:
        """Busca un artículo por su hash SHA-256."""
        stmt = select(Article).where(Article.content_hash == content_hash)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_url(self, url: str) -> Optional[Article]:
        """Busca un artículo por su URL canónica."""
        stmt = select(Article).where(Article.url == url)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()


    async def create_if_not_exists(self, article_in: ArticleCreate) -> tuple[Article, bool]:
        """
        Inserta un nuevo artículo sólo si no existe previamente por hash o por URL.
        Retorna una tupla (artículo, creado: bool).
        """
        # Si no viene con hash calculado, lo sacamos al vuelo
        hash_to_check = article_in.content_hash or article_in.calculate_hash()

        # 1. Comprobar primero por hash (mas rapido al estar indexado)
        existing = await self.get_by_hash(hash_to_check)
        if existing:
            return existing, False

        # 2. Comprobamos por URL por si cambio una coma en el texto pero es la misma noticia
        existing_url = await self.get_by_url(str(article_in.url))
        if existing_url:
            return existing_url, False

        # 3. Si no existe, creamos la nueva entidad
        new_article = Article(
            title=article_in.title,
            content=article_in.content,
            url=str(article_in.url),
            source=article_in.source,
            published_at=article_in.published_at,
            author=article_in.author,
            tickers=article_in.tickers,
            content_hash=hash_to_check
        )

        self.session.add(new_article)
        await self.session.commit()
        await self.session.refresh(new_article)

        return new_article, True

    @staticmethod
    def _base_filtered_stmt(
        source: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ):
        """Construye la consulta base ordenada por fecha y con filtros comunes aplicados."""
        stmt = select(Article).order_by(Article.published_at.desc())

        if source:
            stmt = stmt.where(Article.source == source)
        if date_from:
            stmt = stmt.where(Article.published_at >= date_from)
        if date_to:
            stmt = stmt.where(Article.published_at <= date_to)

        return stmt

    async def list_articles(
        self,
        skip: int = 0,
        limit: int = 50,
        source: Optional[str] = None,
        ticker: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> list[Article]:
        """Retorna una lista paginada de artículos ordenados por fecha de publicación descendente."""
        stmt = self._base_filtered_stmt(source=source, date_from=date_from, date_to=date_to)
        clean_ticker = ticker.strip().upper() if ticker and ticker.strip() else None

        if clean_ticker:
            stmt = stmt.where(cast(Article.tickers, String).ilike(f'%"{clean_ticker}"%'))
            result = await self.session.execute(stmt)
            articles = [
                art for art in result.scalars().all()
                if clean_ticker in [t.upper() for t in (art.tickers or [])]
            ]
            return articles[skip : skip + limit]

        stmt = stmt.offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    def _extract_search_terms(query: str) -> list[str]:
        """Extrae términos relevantes de una consulta eliminando palabras vacías cortas."""
        raw_tokens = [tok.strip(".,;:¿?¡!()[]{}\"'").lower() for tok in query.split()]
        terms = [tok for tok in raw_tokens if len(tok) >= 3 and tok not in _SPANISH_STOPWORDS]
        return list(dict.fromkeys(terms))

    async def search_for_rag(
        self,
        ticker: Optional[str] = None,
        query: Optional[str] = None,
        source: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 5,
    ) -> list[Article]:
        """
        Recupera noticias relevantes de SQLite para construir el contexto RAG.
        Permite filtrar por ticker, palabras clave en titular/cuerpo, portal y rango de fechas.
        """
        stmt = self._base_filtered_stmt(source=source, date_from=date_from, date_to=date_to)

        clean_ticker = ticker.strip().upper() if ticker and ticker.strip() else None
        if clean_ticker:
            stmt = stmt.where(cast(Article.tickers, String).ilike(f'%"{clean_ticker}"%'))

        terms = self._extract_search_terms(query) if query and query.strip() else []
        if terms:
            term_clauses = [
                or_(Article.title.ilike(f"%{term}%"), Article.content.ilike(f"%{term}%"))
                for term in terms
            ]
            stmt = stmt.where(or_(*term_clauses))

        # Ampliamos ligeramente la ventana para filtrar/ordenar con precisión en Python
        fetch_window = max(limit * 3, 20)
        stmt = stmt.limit(fetch_window)

        result = await self.session.execute(stmt)
        articles = list(result.scalars().all())

        if clean_ticker:
            articles = [
                art for art in articles
                if clean_ticker in [t.upper() for t in (art.tickers or [])]
            ]

        if terms:
            def relevance_score(art: Article) -> int:
                title_low = art.title.lower()
                content_low = art.content.lower()
                return sum((2 if t in title_low else 0) + (1 if t in content_low else 0) for t in terms)

            articles.sort(key=lambda a: (relevance_score(a), a.published_at), reverse=True)

        return articles[:limit]

    async def get_recent_by_ticker(self, ticker: str, limit: int = 5) -> list[Article]:
        """Atajo para recuperar las últimas noticias asociadas a un ticker concreto."""
        return await self.search_for_rag(ticker=ticker, limit=limit)

    async def count_articles(self) -> int:
        """Devuelve el total de artículos registrados en la base de datos."""
        stmt = select(func.count(Article.id))
        result = await self.session.execute(stmt)
        return result.scalar_one() or 0

    async def list_tickers(self) -> list[str]:
        """Devuelve la lista ordenada de tickers únicos presentes en los artículos."""
        stmt = select(Article.tickers)
        result = await self.session.execute(stmt)
        unique: set[str] = set()
        for tickers in result.scalars().all():
            for ticker in tickers or []:
                clean = ticker.strip().upper()
                if clean:
                    unique.add(clean)
        return sorted(unique)

