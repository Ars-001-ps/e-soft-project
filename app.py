import pandas as pd
import os
from flask_sqlalchemy import SQLAlchemy
import json
from flask import Flask, request, render_template, render_template_string

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:1234@localhost:5433/project'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

upload_folder = 'uploads'
os.makedirs(upload_folder, exist_ok=True)

class UploadedFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200), nullable=False)
    filepath = db.Column(db.String(200), nullable=False)
    stats = db.Column(db.Text, nullable=True)

with app.app_context():
    db.create_all()

@app.route('/', methods=['GET'])
def home():
    return render_template_string("""
        <html>
            <body>
                <h1>Загрузите файл</h1>
                <form action='/upload' method='POST' enctype='multipart/form-data'>
                    <input type='file' name='file'>
                    <input type='submit' value='Отправить'>
                </form>
            </body>
        </html>
    """)

@app.route("/upload", methods=["POST"])
def upload_file():
    if 'file' not in request.files:
        return 'нет файла в запросе', 400
    file = request.files['file']
    if file.filename == '':
        return 'файл не выбран', 400

    filename = file.filename
    filepath = os.path.join(upload_folder, filename)
    file.save(filepath)

    if filename.lower().endswith('.csv'):
        df = pd.read_csv(filepath)
    elif filename.lower().endswith('.xlsx'):
        df = pd.read_excel(filepath)
    else:
        return 'Недопустимый формат файла', 400

    numeric_df = df.select_dtypes(['number'])
    numeric_df = numeric_df.reset_index(drop=True)
    mean_values = numeric_df.mean()
    median_values = numeric_df.median()

    if len(numeric_df.columns) > 1:
        correlation = numeric_df.corr().to_dict()
    else:
        correlation = None

    stats_full = {
        'filename': filename,
        'mean': mean_values.to_dict(),
        'median': median_values.to_dict(),
        'correlation': correlation
    }

    new_record = UploadedFile(
        filename=filename,
        filepath=filepath,
        stats=json.dumps(stats_full)
    )
    db.session.add(new_record)
    db.session.commit()

    return json.dumps(stats_full)
@app.route("/data/stats", methods=["GET"])
def get_stats():
    last_file = UploadedFile.query.order_by(UploadedFile.id.desc()).first()
    if not last_file:
        return json.dumps({"error": "Нет загруженных файлов"}), 404
    return json.dumps(json.loads(last_file.stats))



@app.route("/data/clean", methods=["GET"])
def clean_data():
    last_file = UploadedFile.query.order_by(UploadedFile.id.desc()).first()
    if not last_file:
        return json.dumps({"error": "Нет файлов"}), 404

    if last_file.filename.endswith(".csv"):
        df = pd.read_csv(last_file.filepath)
    else:
        df = pd.read_excel(last_file.filepath)


    before = len(df)
    df = df.drop_duplicates()
    for col in df.columns:
        if df[col].dtype in ["int64", "float64"]:
            df[col] = df[col].fillna(df[col].median())
        else:
            df[col] = df[col].fillna("Unknown")
    after = len(df)

    name, ext = os.path.splitext(last_file.filename)
    cleaned_name = f"{name}_cleaned{ext}"
    cleaned_path = os.path.join(upload_folder, cleaned_name)
    if ext == ".csv":
        df.to_csv(cleaned_path, index=False)
    else:
        df.to_excel(cleaned_path, index=False)

    new_record = UploadedFile(
        filename=cleaned_name,
        filepath=cleaned_path,
        stats=json.dumps({"cleaned_from": last_file.filename, "rows_removed": before - after})
    )
    db.session.add(new_record)
    db.session.commit()

    return json.dumps({
        "message": "Данные очищены",
        "original_rows": before,
        "cleaned_rows": after,
        "cleaned_file": cleaned_name
    })
if __name__ == '__main__':
    app.run(debug=True)