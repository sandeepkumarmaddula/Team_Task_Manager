from flask import Flask, send_from_directory, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, get_jwt_identity
from config import Config
from models import db, User, Project, Task
from auth_middleware import jwt_required, get_current_user, admin_required
from datetime import datetime, date, timedelta
import bcrypt
import os
from sqlalchemy import func, case

app = Flask(__name__, static_folder='static', template_folder='templates')
app.config.from_object(Config)

CORS(app, origins=app.config.get('CORS_ORIGINS', '*'))
jwt = JWTManager(app)
db.init_app(app)

# ============ AUTH ROUTES ============

@app.route('/api/auth/signup', methods=['POST'])
def signup():
    try:
        data = request.get_json()
        
        if not data.get('name') or not data.get('email') or not data.get('password'):
            return jsonify({'error': 'Name, email, and password are required'}), 400
        
        if User.query.filter_by(email=data['email']).first():
            return jsonify({'error': 'Email already registered'}), 409
        
        hashed = bcrypt.hashpw(data['password'].encode('utf-8'), bcrypt.gensalt())
        
        user = User(
            name=data['name'],
            email=data['email'],
            password=hashed.decode('utf-8'),
            role=data.get('role', 'member')
        )
        
        db.session.add(user)
        db.session.commit()
        
        return jsonify({'message': 'User created successfully', 'user': user.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        
        if not data.get('email') or not data.get('password'):
            return jsonify({'error': 'Email and password are required'}), 400
        
        user = User.query.filter_by(email=data['email']).first()
        
        if not user or not bcrypt.checkpw(data['password'].encode('utf-8'), user.password.encode('utf-8')):
            return jsonify({'error': 'Invalid credentials'}), 401
        
        access_token = create_access_token(identity=str(user.id))
        
        return jsonify({
            'message': 'Login successful',
            'token': access_token,
            'user': user.to_dict()
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/auth/users', methods=['GET'])
@jwt_required
def get_users():
    current_user = get_current_user()
    if not current_user or not current_user.is_admin():
        return jsonify({'error': 'Admin access required'}), 403
    
    users = User.query.filter_by(is_active=True).all()
    return jsonify([u.to_dict() for u in users]), 200

# ============ PROJECT ROUTES ============

@app.route('/api/projects', methods=['GET'])
@jwt_required
def get_projects():
    current_user = get_current_user()
    
    if current_user.is_admin():
        projects = Project.query.order_by(Project.created_at.desc()).all()
    else:
        projects = Project.query.join(Task).filter(
            Task.assigned_to == current_user.id
        ).distinct().order_by(Project.created_at.desc()).all()
    
    return jsonify([p.to_dict() for p in projects]), 200

@app.route('/api/projects', methods=['POST'])
@jwt_required
def create_project():
    current_user = get_current_user()
    data = request.get_json()
    
    if not data.get('name') or len(data['name']) < 3:
        return jsonify({'error': 'Project name must be at least 3 characters'}), 400
    
    project = Project(
        name=data['name'],
        description=data.get('description', ''),
        created_by=current_user.id
    )
    
    db.session.add(project)
    db.session.commit()
    
    return jsonify({'message': 'Project created', 'project': project.to_dict()}), 201

@app.route('/api/projects/<int:project_id>', methods=['DELETE'])
@jwt_required
@admin_required
def delete_project(project_id):
    project = Project.query.get(project_id)
    if not project:
        return jsonify({'error': 'Project not found'}), 404
    
    db.session.delete(project)
    db.session.commit()
    
    return jsonify({'message': 'Project deleted'}), 200

# ============ TASK ROUTES ============

@app.route('/api/tasks', methods=['GET'])
@jwt_required
def get_tasks():
    current_user = get_current_user()
    
    status = request.args.get('status')
    project_id = request.args.get('project_id')
    
    query = Task.query
    
    if not current_user.is_admin():
        query = query.filter_by(assigned_to=current_user.id)
    
    if status:
        query = query.filter_by(status=status)
    if project_id:
        query = query.filter_by(project_id=project_id)
    
    tasks = query.order_by(Task.due_date.asc(), Task.created_at.desc()).all()
    
    return jsonify([t.to_dict() for t in tasks]), 200

@app.route('/api/tasks', methods=['POST'])
@jwt_required
def create_task():
    current_user = get_current_user()
    data = request.get_json()
    
    if not data.get('title') or len(data['title']) < 3:
        return jsonify({'error': 'Task title must be at least 3 characters'}), 400
    
    if not data.get('project_id'):
        return jsonify({'error': 'Project ID is required'}), 400
    
    project = Project.query.get(data['project_id'])
    if not project:
        return jsonify({'error': 'Project not found'}), 404
    
    due_date = None
    if data.get('due_date'):
        due_date = datetime.strptime(data['due_date'], '%Y-%m-%d').date()
    
    task = Task(
        title=data['title'],
        description=data.get('description', ''),
        project_id=data['project_id'],
        assigned_to=data.get('assigned_to'),
        created_by=current_user.id,
        status=data.get('status', 'pending'),
        priority=data.get('priority', 'medium'),
        due_date=due_date
    )
    
    db.session.add(task)
    db.session.commit()
    
    return jsonify({'message': 'Task created', 'task': task.to_dict()}), 201

@app.route('/api/tasks/<int:task_id>/status', methods=['PATCH'])
@jwt_required
def update_task_status(task_id):
    task = Task.query.get(task_id)
    if not task:
        return jsonify({'error': 'Task not found'}), 404
    
    current_user = get_current_user()
    if not task.can_user_modify(current_user):
        return jsonify({'error': 'Access denied'}), 403
    
    data = request.get_json()
    
    valid_statuses = ['pending', 'in-progress', 'completed', 'cancelled']
    if data['status'] not in valid_statuses:
        return jsonify({'error': 'Invalid status'}), 400
    
    task.status = data['status']
    
    if data['status'] == 'completed' and not task.completed_at:
        task.completed_at = datetime.utcnow()
    elif data['status'] != 'completed':
        task.completed_at = None
    
    db.session.commit()
    
    return jsonify({'message': 'Status updated', 'task': task.to_dict()}), 200

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
@jwt_required
@admin_required
def delete_task(task_id):
    task = Task.query.get(task_id)
    if not task:
        return jsonify({'error': 'Task not found'}), 404
    
    db.session.delete(task)
    db.session.commit()
    
    return jsonify({'message': 'Task deleted'}), 200

# ============ DASHBOARD ROUTES ============

@app.route('/api/dashboard/stats', methods=['GET'])
@jwt_required
def get_stats():
    current_user = get_current_user()
    today = date.today()
    
    if current_user.is_admin():
        total_projects = Project.query.count()
        total_tasks = Task.query.count()
        completed_tasks = Task.query.filter_by(status='completed').count()
        in_progress_tasks = Task.query.filter_by(status='in-progress').count()
        overdue_tasks = Task.query.filter(
            Task.due_date < today,
            Task.status.notin_(['completed', 'cancelled'])
        ).count()
    else:
        total_projects = Project.query.join(Task).filter(
            Task.assigned_to == current_user.id
        ).distinct().count()
        total_tasks = Task.query.filter_by(assigned_to=current_user.id).count()
        completed_tasks = Task.query.filter_by(assigned_to=current_user.id, status='completed').count()
        in_progress_tasks = Task.query.filter_by(assigned_to=current_user.id, status='in-progress').count()
        overdue_tasks = Task.query.filter(
            Task.assigned_to == current_user.id,
            Task.due_date < today,
            Task.status.notin_(['completed', 'cancelled'])
        ).count()
    
    completion_rate = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
    
    return jsonify({
        'total_projects': total_projects,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'in_progress_tasks': in_progress_tasks,
        'overdue_tasks': overdue_tasks,
        'completion_rate': round(completion_rate, 2)
    }), 200

# ============ FRONTEND ============

from flask import request

@app.route('/')
def index():
    return send_from_directory('templates', 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    if os.path.exists(os.path.join('static', path)):
        return send_from_directory('static', path)
    return send_from_directory('templates', 'index.html')

# ============ MAIN ============

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        # Create admin user
        admin = User.query.filter_by(email='admin@example.com').first()
        if not admin:
            hashed = bcrypt.hashpw('admin123'.encode('utf-8'), bcrypt.gensalt())
            admin = User(
                name='Admin User',
                email='admin@example.com',
                password=hashed.decode('utf-8'),
                role='admin'
            )
            db.session.add(admin)
            db.session.commit()
            print("\n" + "="*50)
            print("✅ Admin user created!")
            print("📧 Email: admin@example.com")
            print("🔑 Password: admin123")
            print("="*50 + "\n")
    
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)