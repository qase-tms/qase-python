# ReviewComment


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**hash** | **UUID** | Comment hash, unique identifier of the comment. | [optional] 
**content** | **str** | Comment text in Markdown. | [optional] 
**author_uuid** | **UUID** | Author UUID of the comment creator (see &#x60;GET /author&#x60;). | [optional] 
**attachments** | [**List[AttachmentHash]**](AttachmentHash.md) |  | [optional] 
**created_at** | **datetime** |  | [optional] 
**updated_at** | **datetime** |  | [optional] 

## Example

```python
from qase.api_client_v1.models.review_comment import ReviewComment

# TODO update the JSON string below
json = "{}"
# create an instance of ReviewComment from a JSON string
review_comment_instance = ReviewComment.from_json(json)
# print the JSON string representation of the object
print(ReviewComment.to_json())

# convert the object into a dict
review_comment_dict = review_comment_instance.to_dict()
# create an instance of ReviewComment from a dict
review_comment_from_dict = ReviewComment.from_dict(review_comment_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


