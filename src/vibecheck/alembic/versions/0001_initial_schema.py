"""Initial database schema for Vibecheck.

Creates all tables shared between library types, plus type-specific tables
for music and SFX libraries. Only the relevant set of tables is used per
library, but having all defined in the metadata enables Alembic autogenerate.

Revision ID: 0001
Revises: None
Create Date: 2026-07-28
"""

from typing import Final

import sqlalchemy as sa
from alembic import op

revision: Final[str] = "0001"
down_revision: Final[str | None] = None


def upgrade() -> None:
    """Create all Vibecheck tables."""
    op.create_table(
        "audio_files",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("path", sa.String(1024), nullable=False),
        sa.Column("original_name", sa.String(512), nullable=False),
        sa.Column("format", sa.String(10), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=True),
        sa.Column("source_library", sa.String(256), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("used", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "type",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'music'"),
        ),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("error_message", sa.String(1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("path"),
        sa.UniqueConstraint("checksum"),
    )
    op.create_index("idx_audio_files_status", "audio_files", ["status"])

    op.create_table(
        "usage_entries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("file_id", sa.Integer(), nullable=False),
        sa.Column("project", sa.String(256), nullable=False),
        sa.Column("role", sa.String(128), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=False),
        sa.Column("notes", sa.String(1024), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["audio_files.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index("idx_usage_file_id", "usage_entries", ["file_id"])

    op.create_table(
        "metadata_tags",
        sa.Column("file_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(512), nullable=True),
        sa.Column("artist", sa.String(256), nullable=True),
        sa.Column("album", sa.String(256), nullable=True),
        sa.Column("genre", sa.String(128), nullable=True),
        sa.Column("mood", sa.String(128), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("track_number", sa.Integer(), nullable=True),
        sa.Column("bitrate", sa.Integer(), nullable=True),
        sa.Column("sample_rate", sa.Integer(), nullable=True),
        sa.Column("channels", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("file_id"),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["audio_files.id"],
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "analysis_results",
        sa.Column("file_id", sa.Integer(), nullable=False),
        sa.Column("tempo", sa.Float(), nullable=True),
        sa.Column("key", sa.String(16), nullable=True),
        sa.Column("energy", sa.Float(), nullable=True),
        sa.Column("danceability", sa.Float(), nullable=True),
        sa.Column("predicted_genre", sa.String(128), nullable=True),
        sa.Column("genre_confidence", sa.Float(), nullable=True),
        sa.Column("predicted_mood", sa.String(128), nullable=True),
        sa.Column("mood_confidence", sa.Float(), nullable=True),
        sa.Column(
            "analyzed_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.PrimaryKeyConstraint("file_id"),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["audio_files.id"],
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "sfx_metadata",
        sa.Column("file_id", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(1024), nullable=True),
        sa.Column("source_library", sa.String(256), nullable=True),
        sa.Column("original_tags", sa.String(2048), nullable=True),
        sa.PrimaryKeyConstraint("file_id"),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["audio_files.id"],
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "sfx_analysis",
        sa.Column("file_id", sa.Integer(), nullable=False),
        sa.Column("predicted_category", sa.String(128), nullable=True),
        sa.Column("category_confidence", sa.Float(), nullable=True),
        sa.Column("alt_categories", sa.String(1024), nullable=True),
        sa.Column("peak_level", sa.Float(), nullable=True),
        sa.Column("loudness", sa.Float(), nullable=True),
        sa.Column("duration_category", sa.String(32), nullable=True),
        sa.Column(
            "analyzed_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("(datetime('now'))"),
        ),
        sa.PrimaryKeyConstraint("file_id"),
        sa.ForeignKeyConstraint(
            ["file_id"],
            ["audio_files.id"],
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "library_metadata",
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", sa.String(256), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    """Drop all Vibecheck tables."""
    op.drop_table("library_metadata")
    op.drop_table("sfx_analysis")
    op.drop_table("sfx_metadata")
    op.drop_table("analysis_results")
    op.drop_table("metadata_tags")
    op.drop_table("usage_entries")
    op.drop_table("audio_files")
