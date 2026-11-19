from flask import Flask, request, jsonify, url_for, send_file
from google.cloud import datastore
from google.cloud.datastore.query import PropertyFilter
from google.cloud import storage

import requests
import json
import random
import string
import io

from six.moves.urllib.request import urlopen
from jose import jwt
from authlib.integrations.flask_client import OAuth

app = Flask(__name__)
app.secret_key = 'SECRET_KEY'

client = datastore.Client()

PHOTO_BUCKET = 'hw6-photos-shermkai'
ERROR_REQUEST_BODY_INVALID = {'Error': "The request body is invalid"}  # 400
ERROR_UNAUTHORIZED = {'Error': "Unauthorized"}  # 401
ERROR_NO_PERMISSION = {'Error': "You don't have permission on this resource"}  # 403
ERROR_NOT_FOUND = {'Error': "Not found"}  # 404
ERROR_INVALID_INSTRUCTOR = {'Error': "The value of instructor_id is invalid"}  # 409
ERROR_INVALID_ENROLLMENT = {'Error': "Enrollment data is invalid"}  # 409
LOGIN_ATTRIBUTES = ['username', 'password']
COURSE_ATTRIBUTES = ['subject', 'number', 'title', 'term', 'instructor_id']

# Update the values of the following 3 variables
CLIENT_ID = 'VDrQyNpUCy4SmYUhcMbysdJzgzuEY66a'
CLIENT_SECRET = 'k8aki6RpSl3twXH433Ht7pcDstk-z7NUrtaGdPrwpp8wtT8NktfiWkraFc55HTC0'
DOMAIN = 'dev-0vlhygzgaytiysuc.us.auth0.com'

ALGORITHMS = ["RS256"]

oauth = OAuth(app)

auth0 = oauth.register(
    'auth0',
    client_id=CLIENT_ID,
    client_secret=CLIENT_SECRET,
    api_base_url="https://" + DOMAIN,
    access_token_url="https://" + DOMAIN + "/oauth/token",
    authorize_url="https://" + DOMAIN + "/authorize",
    client_kwargs={
        'scope': 'openid profile email',
    },
)


# This code is adapted from https://auth0.com/docs/quickstart/backend/python/01-authorization?_ga=2.46956069.349333901.1589042886-466012638.1589042885#create-the-jwt-validation-decorator


class AuthError(Exception):
    def __init__(self, error, status_code):
        self.error = error
        self.status_code = status_code


@app.errorhandler(AuthError)
def handle_auth_error(ex):
    response = jsonify(ex.error)
    response.status_code = ex.status_code
    return response


# Verify the JWT in the request's Authorization header
def verify_jwt(request):
    if 'Authorization' in request.headers:
        auth_header = request.headers['Authorization'].split()
        token = auth_header[1]
    else:
        raise AuthError({"code": "no auth header",
                         "description":
                             "Authorization header is missing"}, 401)

    jsonurl = urlopen("https://" + DOMAIN + "/.well-known/jwks.json")
    jwks = json.loads(jsonurl.read())
    try:
        unverified_header = jwt.get_unverified_header(token)
    except jwt.JWTError:
        raise AuthError({"code": "invalid_header",
                         "description":
                             "Invalid header. "
                             "Use an RS256 signed JWT Access Token"}, 401)
    if unverified_header["alg"] == "HS256":
        raise AuthError({"code": "invalid_header",
                         "description":
                             "Invalid header. "
                             "Use an RS256 signed JWT Access Token"}, 401)
    rsa_key = {}
    for key in jwks["keys"]:
        if key["kid"] == unverified_header["kid"]:
            rsa_key = {
                "kty": key["kty"],
                "kid": key["kid"],
                "use": key["use"],
                "n": key["n"],
                "e": key["e"]
            }
    if rsa_key:
        try:
            payload = jwt.decode(
                token,
                rsa_key,
                algorithms=ALGORITHMS,
                audience=CLIENT_ID,
                issuer="https://" + DOMAIN + "/"
            )
        except jwt.ExpiredSignatureError:
            raise AuthError({"code": "token_expired",
                             "description": "token is expired"}, 401)
        except jwt.JWTClaimsError:
            raise AuthError({"code": "invalid_claims",
                             "description":
                                 "incorrect claims,"
                                 " please check the audience and issuer"}, 401)
        except Exception:
            raise AuthError({"code": "invalid_header",
                             "description":
                                 "Unable to parse authentication"
                                 " token."}, 401)

        return payload
    else:
        raise AuthError({"code": "no_rsa_key",
                         "description":
                             "No RSA key in JWKS"}, 401)


def all_attributes_present(body_contents, required_attributes):
    """
    Checks if all the required attributes are present in the given request body
    :param body_contents: The request body to parse
    :param required_attributes: The list constant of attributes to compare against
    :return: True if all required attributes are present or false otherwise
    """
    return all(attribute in body_contents for attribute in required_attributes)


def get_user_by_sub(sub):
    query = client.query(kind='users')
    query.add_filter(filter=PropertyFilter('sub', '=', sub))
    return next(query.fetch(limit=1), None)


@app.route('/')
def index():
    return "Please navigate to /users to use this API"


@app.route('/users', methods=['GET'])
def get_users():
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin
    admin = get_user_by_sub(payload['sub'])
    if admin['role'] != 'admin':
        return ERROR_NO_PERMISSION, 403

    # If the user is the admin, get all users
    query = client.query(kind='users')
    all_users = list(query.fetch())

    # Construct response (id, role, sub only)
    response = []
    for entity in all_users:
        user_data = {
            'id': entity.key.id,
            'role': entity['role'],
            'sub': entity['sub']
        }
        response.append(user_data)

    return response, 200


@app.route('/users/<int:user_id>', methods=['GET'])
def get_user(user_id):
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin or the user matching user_id
    requester = get_user_by_sub(payload['sub'])
    if requester['role'] != 'admin' and requester.key.id != user_id:
        return ERROR_NO_PERMISSION, 403

    # Check if user exists
    user_key = client.key('users', user_id)
    user = client.get(user_key)
    if user is None:
        return ERROR_NO_PERMISSION, 403

    response = {
        'id': user.key.id,
        'role': user['role'],
        'sub': user['sub'],
    }

    if user['avatar_name']:
        url = url_for('get_user_avatar', user_id=user_id, _external=True)
        response['avatar_url'] = url
    if user['role'] in {'instructor', 'student'}:
        response['courses'] = []
        query = client.query(kind='courses')
        field = 'student_ids' if user['role'] == 'student' else 'instructor_id'
        query.add_filter(filter=PropertyFilter(field, '=', user_id))
        courses = list(query.fetch())
        for course in courses:
            course_url = url_for('get_course', course_id=course.key.id, _external=True)
            response['courses'].append(course_url)

    return response, 200


@app.route('/users/<int:user_id>/avatar', methods=['POST'])
def post_user_avatar(user_id):
    if 'file' not in request.files:
        return ERROR_REQUEST_BODY_INVALID, 400

    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    user = get_user_by_sub(payload['sub'])
    if user.key.id != user_id:
        return ERROR_NO_PERMISSION, 403

    file_obj = request.files['file']
    storage_client = storage.Client()
    bucket = storage_client.get_bucket(PHOTO_BUCKET)

    # Randomly generate and store file name
    characters = string.ascii_letters + string.digits
    random_name = ''.join(random.choices(characters, k=15))
    blob = bucket.blob(random_name)
    user['avatar_name'] = random_name
    client.put(user)

    # Go to beginning of file object and upload
    file_obj.seek(0)
    blob.upload_from_file(file_obj)

    url = url_for('get_user_avatar', user_id=user_id, _external=True)
    return {'avatar_url': url}, 200


@app.route('/users/<int:user_id>/avatar', methods=['GET'])
def get_user_avatar(user_id):
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    user = get_user_by_sub(payload['sub'])
    if user.key.id != user_id:
        return ERROR_NO_PERMISSION, 403

    file_name = user['avatar_name']
    if not file_name:
        return ERROR_NOT_FOUND, 404

    storage_client = storage.Client()
    bucket = storage_client.get_bucket(PHOTO_BUCKET)

    # Create blob and file object with the user's avatar name
    blob = bucket.blob(file_name)
    file_obj = io.BytesIO()

    # Download the file, seek to start, and send
    blob.download_to_file(file_obj)
    file_obj.seek(0)
    return send_file(file_obj, mimetype='image/x-png', download_name=file_name)


@app.route('/users/<int:user_id>/avatar', methods=['DELETE'])
def delete_user_avatar(user_id):
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    user = get_user_by_sub(payload['sub'])
    if user.key.id != user_id:
        return ERROR_NO_PERMISSION, 403

    file_name = user['avatar_name']
    if not file_name:
        return ERROR_NOT_FOUND, 404

    storage_client = storage.Client()
    bucket = storage_client.get_bucket(PHOTO_BUCKET)
    blob = bucket.blob(file_name)

    blob.delete()
    user['avatar_name'] = ""
    client.put(user)
    return '', 204


@app.route('/courses', methods=['POST'])
def post_course():
    content = request.get_json()
    if not all_attributes_present(content, COURSE_ATTRIBUTES):
        return ERROR_REQUEST_BODY_INVALID, 400

    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin
    admin = get_user_by_sub(payload['sub'])
    if admin['role'] != 'admin':
        return ERROR_NO_PERMISSION, 403

    # Check if the given instructor id is valid
    instructor_key = client.key('users', content['instructor_id'])
    user = client.get(instructor_key)
    if user['role'] != 'instructor':
        return ERROR_INVALID_INSTRUCTOR, 409

    new_course = datastore.entity.Entity(key=client.key('courses'))
    new_course.update({
        'instructor_id': content['instructor_id'],
        'number': content['number'],
        'subject': content['subject'],
        'term': content['term'],
        'title': content['title'],
        'student_ids': []
    })

    client.put(new_course)
    new_course['id'] = new_course.key.id
    new_course['self'] = url_for('get_course', course_id=new_course.key.id, _external=True)
    new_course.pop('student_ids')
    return new_course, 201


@app.route('/courses', methods=['GET'])
def get_courses():
    offset = request.args.get('offset', default=0, type=int)
    limit = request.args.get('limit', default=3, type=int)

    query = client.query(kind='courses')
    query.order = ['subject']
    courses = list(query.fetch())

    # Construct response for this page's courses (excluding students)
    courses_in_page = []
    for course in courses[offset:(offset + limit)]:
        new_course = {
            'id': course.key.id,
            'instructor_id': course['instructor_id'],
            'number': course['number'],
            'self': url_for('get_course', course_id=course.key.id, _external=True),
            'subject': course['subject'],
            'term': course['term'],
            'title': course['title']
        }
        courses_in_page.append(new_course)

    return {
        'courses': courses_in_page,
        'next': url_for('get_courses', offset=offset + 3, limit=3, _external=True)
    }


@app.route('/courses/<int:course_id>', methods=['GET'])
def get_course(course_id):
    course_key = client.key('courses', course_id)
    course = client.get(course_key)

    if not course:
        return ERROR_NOT_FOUND, 404

    return {
        'id': course_id,
        'instructor_id': course['instructor_id'],
        'number': course['number'],
        'self': url_for('get_course', course_id=course_id, _external=True),
        'subject': course['subject'],
        'term': course['term'],
        'title': course['title']
    }


@app.route('/courses/<int:course_id>', methods=['PATCH'])
def patch_course(course_id):
    content = request.get_json()
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin and the course exists
    course_key = client.key('courses', course_id)
    course = client.get(course_key)
    admin = get_user_by_sub(payload['sub'])
    if admin['role'] != 'admin' or not course:
        return ERROR_NO_PERMISSION, 403

    # Check if the given instructor id is valid if one was given
    if content.get('instructor_id'):
        instructor_key = client.key('users', content['instructor_id'])
        instructor = client.get(instructor_key)
        if not instructor or instructor['role'] != 'instructor':
            return ERROR_INVALID_INSTRUCTOR, 409

    for key in content:
        course[key] = content[key]
    client.put(course)

    return {
        'id': course_id,
        'instructor_id': course['instructor_id'],
        'number': course['number'],
        'self': url_for('get_course', course_id=course_id, _external=True),
        'subject': course['subject'],
        'term': course['term'],
        'title': course['title']
    }


@app.route('/courses/<int:course_id>', methods=['DELETE'])
def delete_course(course_id):
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin
    admin = get_user_by_sub(payload['sub'])
    if admin['role'] != 'admin':
        return ERROR_NO_PERMISSION, 403

    course_key = client.key('courses', course_id)
    course = client.get(course_key)
    if not course:
        return ERROR_NO_PERMISSION, 403

    client.delete(course)
    return '', 204


@app.route('/courses/<int:course_id>/students', methods=['PATCH'])
def patch_course_students(course_id):
    content = request.get_json()
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin or the instructor of this course
    user = get_user_by_sub(payload['sub'])
    course_key = client.key('courses', course_id)
    course = client.get(course_key)
    if course is None or (user['role'] != 'admin' and course['instructor_id'] != user.key.id):
        return ERROR_NO_PERMISSION, 403

    student_ids = course['student_ids']
    query = client.query(kind='users')
    query.add_filter(filter=PropertyFilter('role', '=', 'student'))
    valid_ids = [student.key.id for student in list(query.fetch())]

    for id in content['add']:
        if id in content['remove'] or id not in valid_ids:
            return ERROR_INVALID_ENROLLMENT, 409
        if id in student_ids:
            continue
        student_ids.append(id)

    for id in content['remove']:
        if id not in valid_ids:
            return ERROR_INVALID_ENROLLMENT, 409
        if id not in student_ids:
            continue
        student_ids.remove(id)

    course['student_ids'] = student_ids
    client.put(course)
    return '', 200


@app.route('/courses/<int:course_id>/students', methods=['GET'])
def get_course_students(course_id):
    try:
        payload = verify_jwt(request)
    except AuthError:
        return ERROR_UNAUTHORIZED, 401

    # Check if this user is the admin or the instructor of this course
    user = get_user_by_sub(payload['sub'])
    course_key = client.key('courses', course_id)
    course = client.get(course_key)
    if course is None or (user['role'] != 'admin' and course['instructor_id'] != user.key.id):
        return ERROR_NO_PERMISSION, 403

    return course['student_ids'], 200


# Decode the JWT supplied in the Authorization header
@app.route('/decode', methods=['GET'])
def decode_jwt():
    payload = verify_jwt(request)
    return payload


@app.route('/users/login', methods=['POST'])
def login_user():
    """
    Generates a JWT from the Auth0 domain and returns it.
    The request is a JSON body with the "username" and "password" of a user registered with this Auth0 domain.
    :return: JSON with the JWT as the value of the property "token" if successful or an error otherwise
    """
    content = request.get_json()

    if not all_attributes_present(content, LOGIN_ATTRIBUTES):
        return ERROR_REQUEST_BODY_INVALID, 400

    username = content["username"]
    password = content["password"]
    body = {'grant_type': 'password', 'username': username,
            'password': password,
            'client_id': CLIENT_ID,
            'client_secret': CLIENT_SECRET
            }
    headers = {'content-type': 'application/json'}
    url = 'https://' + DOMAIN + '/oauth/token'
    r = requests.post(url, json=body, headers=headers).json()

    if r.get('error') is not None:
        return ERROR_UNAUTHORIZED, 401

    response = {'token': r['id_token']}
    return response, 200, {'Content-Type': 'application/json'}


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=8080, debug=True)
