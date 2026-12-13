from pathlib import Path
from alembic import op
revision='0001'
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    for statement in Path(__file__).with_name('0001_schema.sql').read_text().split(';'):
        if statement.strip(): op.execute(statement.strip())
def downgrade():
    for table in ['participant_answers','participants','game_sessions','answer_options','questions','quizzes','users','answer_types','session_statuses','quiz_statuses','access_types']:
        op.drop_table(table)
